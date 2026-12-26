# v2 Phase 3 report: richer code art, tunnel view, cutaway prep

10 November 2026. Branch `v2-phase3`, into `v2`. Test area only. **Spent: $0.** No pod was created.

## 1. The short version

- **Gate G2 is recorded:** method A (all code) for the whole city, in the owner's words "A, enrich in code
  (Recommended)". B and C are stopped. (`research/v2/DECISIONS.md`, `PLAN_V2.md` section 7.)
- **A is richer.** The Bock and the valley cliffs are now bedded sandstone, walls are coursed stone, the ground has
  paving, setts, lawns and garden flowers, trees are lobed crowns in many greens, and buildings have more colours,
  stone surrounds round every window and door, ashlar and banded ground floors. All of it is code, from the data or
  from seeded rules. It is closer to v1 but not at v1's richness yet (section 6).
- **Every gate passes:** 56 of 56 build stages, 248 gate entries (247 before the painted cathedral; the new one is
  K3's "no side too small to measure"). No threshold was changed.
- **Tunnel view is built** (`?xray`, a button, or X held): X1–X8 pass.
- **Landmark cutaways are built** for the cathedral, the palace and the abbey: the cut from the 3D model, shown
  in place in the viewer (`?cutaway`). The cathedral's interior is painted (since 13 November, section 9, "In the
  map"); the palace and the abbey have a placeholder interior. The Bock casemates' cutaway is not built.
- **Two quotes are in the ledger, not approved:** q0012 (cathedral, at most $0.54) and q0013 (the other three, at
  most $0.90). (q0013 was dropped on 13 November, unspent: section 10.)
- **Added 13 November:** the cathedral's painting was tried once, for $0.43. The interior style works; no painting
  passed the checks. Section 9 has the run, the free fixes and the new quote q0015 (not approved).
- **Added later on 13 November:** q0015 ran ($0.47, four paintings, none passes). The light check was then looked
  into at $0 and corrected; the best painting still fails it. The placeholder stays (section 9).
- **Added last on 13 November: the cathedral's painting is in the map.** The owner took `cathedral-open_1` by
  eye ("Take it on my eye (Recommended)"). For painted cutaways the light check is now a reported number; the other
  checks stay gates, and the owner's eye (K7) is recorded per landmark. $0. Section 9, "In the map".
- **Added after that on 13 November, three decisions of the owner (section 10):** a cutaway's opening is lit by
  the sky only; churches have church facades, in code; quote q0013 is dropped. $0, no pod. 57 of 57 stages, 273
  gate entries, 0 fail, no threshold changed.
- **Added at the end of 13 November (section 11):** the building beside St Michael's is a house again ("Back to
  a house"), and church outsides got one more round of code art ("One more round"): windows sized to the wall,
  tracery, buttresses, a portal and a rose on the entrance front, belfry openings, a clearer glow at night. $0, no
  pod. 57 of 57 stages, 278 gate entries, 0 fail, no threshold changed.
- `data/v2/test/release/current.json` points at the final A build (`7c39be2ef469`), which holds the painted
  cathedral cutaway, the sky light rule's settings and the church facades of both rounds.

## 2. What changed in the look

Before/after sheets, each at day, golden hour and night (top row before, bottom row after), under 1 MB each:

| Place | File |
|---|---|
| Grund | `v2/docs/img/test_phase3_grund.jpg` |
| The Bock | `v2/docs/img/test_phase3_bock.jpg` |
| Neumünster Abbey | `v2/docs/img/test_phase3_abbey.jpg` |
| Facade close-up (2:1) | `v2/docs/img/test_phase3_facade.jpg` |

Made with `python -m v2.build.sheets <before release> <after release>`: screenshots of the real viewer, so the code
lighting is what is shown.

| Layer | Added | Code |
|---|---|---|
| 1 Ground | A **rock** class on the scene's cliff cells: level sandstone beds with ledges, joints and a tone per block. Stone slabs on paved land, setts on squares, gravel on car parks and rail ground, patchy lawns with flecks, flowers in gardens, mown stripes on pitches. | `v2/layers/detail.py`, `render.py` |
| 2 Relief | Cliffs keep only the form shading (the rock is drawn in layer 1). Built walls are coursed masonry; OSM cliffs and embankments are bedded rock. | `render.py` |
| 3 Water | A paler band of shallows, 0.8 m wide, along the banks. Water stays flat. | `render.py` |
| 4 Transport | Setts on pedestrian streets, paths and steps; a fine grain on asphalt. | `render.py` |
| 5 Buildings | Each building in its own tone. 13 facade colours (was 8), 7 roof colours (was 4). Ashlar on stone buildings, a banded ground floor on some, a faint mottle on render. A stone surround, lintel with keystone and sill at every window; a surround and lintel at every door. Windows with a cross or six panes, each window's glass its own tone. Gravel on flat roofs. The cathedral, palace and abbey get their real materials from a small data file. | `art_a.py`, `v2/data/structures/landmark_styles.json` |
| 7 Trees | Broadleaf crowns are a core with five to seven lobes and one on top; conifers are three tiers. Each tree has its own depth of green and leans warm or cool. A lighter ink line where lobes meet. | `render.py` (`crown_lobes`) |
| 14 Look | The saturation cap went from 0.62 to 0.68, so the richer colours are not flattened. Ink is unchanged. | `v2/config/light.json` |

- Nothing is baked: every pattern is a function of the pixel's place on its surface and a hash, never of the sun.
- No shape of a crown goes beyond the tree's measured width or height (unit test).
- Nothing that moves is drawn.
- Day light: the light pass is unchanged. The pictures differ because the art changed.

**One change to how roofs are drawn, forced by a gate.** With the new roof colours one tiled roof failed the
no-baked-shadows gate (6.5% against 5%). The cause was the roof lines, not light: at 0.125 m a pixel, tile rows of
0.34 m filled more than half the pixels of a roof face, so a face seen square on came out darker than one seen at a
grazing angle. Roof courses are now 0.45 m (tile) and 0.5 m (slate) and fade out on faces too foreshortened to hold
them. The worst building is now at 4.0% (Phase 2: 4.97%).

**Tile coding.** Ground and transport tiles are lossy WebP at quality 96 (was 90), because they now carry fine
detail. Their bytes grow about 1.5 times. Layers 5–7, relief and water stay lossless.

## 3. Gates

From `v2/docs/results/g3_test.json` (`python -m v2.build test g3`). Thresholds are the build's own.

| Brief or check | Result | Limit | Phase 2 (A) |
|---|---|---|---|
| Build | **56 of 56 stages** | all | 50 of 50 |
| #5 No baked shadows (L5.1): materials over 5% | **0 of 226**; worst 4.0% (buildings), ground 1.4%, structures 2.7% | 0 | 0; worst 4.97% |
| L1.2 ground, north vs south slopes | **0.8%** | ≤ 2% | 0.04% |
| #6 Line score, building edges (L5.2) | **96.33%** | ≥ 95% | 98.05% |
| #6 Line score, window rows | **99.84%** | ≥ 95% | 99.30% |
| #9 No cars (OWL), all 7 layers | **0 detections** | 0 | 0 |
| Seams, layers 5–7 and relief | **0.0** | ≤ 3 | 0.0 |
| Seams, ground / water / transport | **2.65 / 1.50 / 1.40** | ≤ 3 | 2.48 / 1.50 / 1.75 |
| #4 Layer independence (C1a, C1b) | **0, 0** | 0 | 0, 0 |
| C1c built tile vs renderer | **2.21** | ≤ 3 | 2.62 |
| Layer checks L1.1, L2.1, L2.2, L3.1, L4.1, L4.3, L4.6, L8.1–L8.3, P-1 | **all pass** (L4.1 100%) | | pass |
| #7 Cars on drawn road / transit on track | **99.974% / 100%** | ≥ 99.5% | pass |
| #8 Depth test at portals and bridges (C4) | **0 mismatches** | 0 | 0 |
| Vehicle height jumps | **0.33 m, 0.05 m** | ≤ 0.5 m | pass |
| Viewer: layer off leaves no trace (7 layers) | **0 pixels** each | 0 | 0 |
| Viewer: shadows match the reference at 10:00, 13:00, 16:00 | **98.6%, 99.6%, 97.2%** | ≥ 97% | pass |
| Look pass applied twice (V7) | **0** | ≤ 1 | 0 |
| Speed: first view / panning (desktop) | **0.096 s / 91 fps** (13 Nov build; 0.086 s / 95 fps on 10 Nov) | ≤ 0.5 s / ≥ 60 | 0.094 s / 94 fps |
| Data checks, no patching, ledger | **all pass** | | pass |

Three numbers moved towards their limits and are worth knowing:
- **Building edges, 98.05% to 96.33%.** It fell when the roof lines became soft (98.2% to 96.7% between two
  builds that differed only in that). I did not find out why in detail. It passes with 1.3 points to spare.
- **Shadows at 16:00, 97.2% against 97%.** The viewer's shadows are compared with a reference; lobed crowns have
  more edge. It passes with little room.
- **Ground seams, 2.65 against 3.** This is the lossy coding, not a seam in the drawing.

## 4. Tunnel view (X1–X8)

`?xray` in the address, the "Tunnel view" button, or X held. The city fades to 35% and the tunnels show at their
real path and depth from the transport graph, darker per 10 m of depth, with vehicles moving inside.
Spec as built: `v2/docs/specs/tunnel-view.md`. Pictures: `v2/docs/img/test_xray_day.jpg`, `test_xray_night.jpg`,
`test_xray_casemates.jpg`. 193 tubes, 5.2 km: 166 tunnel edges, 1 passage, 26 casemate galleries.

| Check | Result | Limit |
|---|---|---|
| X1 Tunnels in the right place | 0 edges under 99% within 1 px | 0 |
| X2 Right depth | 0.51 cm; cover matches the graph (0.0 m) | ≤ 1 cm; ± 0.5 m |
| X3 Vehicles only inside tunnels | 0 wrong pixels; over a simulated day 0 others drawn, 0 lost, 0 outside their tube | 0 |
| X4 The fade | off after on: 0 pixels differ; faded city vs reference 0.65/255; seams 0.08 | 0; ≤ 1; ≤ 3 |
| X5 Layer toggles | 0 pixels of each of the 7 layers; tunnels unchanged (0.6/255) | 0; ≤ 1 |
| X6 Portals agree | 0.49 px over 36 portals | ≤ 1 px |
| X7 Casemates | from their data; at least 1.02 m of rock above; 0 pixels outside tunnel view | ≥ 1 m; 0 |
| X8 Speed | 1 frame to toggle; 94.5 fps panning | ≤ 1; ≥ 60 |

- With `?xray` absent, the viewer's frame is identical to before the feature (0 pixels at 5 views, day and night).
- **Reported, not gated (X3e):** 555 vehicle samples are partly behind their own tube's floor. A vehicle is a level
  box, and the René Konen tunnel's profile dips steeply (about 18%) at one place.
- **The casemates are an approximate hand model**, not a survey (`v2/data/structures/casemates.json`): one main
  gallery of 110 m and 25 side galleries, from published descriptions.
- X8 was measured on this laptop, headless. No phone was measured.

## 5. Landmark cutaways (free part) and the quotes

Spec as built: `v2/docs/specs/landmark-cutaways.md`. `?cutaway` (or `?cutaway=cathedral,palace`), or the
"Cutaways" button. Pictures: `v2/docs/img/test_cutaway_<cathedral|palace|abbey>_placeholder.jpg` (whole beside
cut) and `..._viewer.jpg` (in the map). The cathedral's two show its placeholder, as it was until 13 November; the
painted cathedral in the map is `test_cutaway_cathedral_map.jpg` and `..._map_wide.jpg` (section 9).

- **Built for three:** Notre-Dame Cathedral, the Grand Ducal Palace, Neumünster Abbey. The cuts are data
  (`v2/data/structures/cutaways.json`); the slice, the cut faces and the inside faces come from the 3D model; the
  interior is a plain code placeholder (the palace and the abbey) or the adopted painting (the cathedral, since
  13 November); the inputs for a painting are written by the build.
- **Checks:** K0–K6 on the tiles, 46 gates pass; in the browser, 42 gates pass. The table is of 10 November
  (placeholders); the painted cathedral's numbers are in section 9, "In the map".

| Check | Cathedral | Palace | Abbey |
|---|---|---|---|
| K1 cut outline within 1 px (≥ 95%) | 100% | 100% | 99.78% |
| K1 cut pixels outside the model | 0 | 0 | 0 |
| K2 interior pixels outside the opening; mask covered | 0; 100% | 0; 100% | 0; 100% |
| K5 depth vs the model (≤ 1 cm) | 0.5 cm | 0.5 cm | 0.5 cm |
| K5 vehicles and labels depth-tested in the viewer | 0 wrong | 0 wrong | 0 wrong |
| K6 off means off (pixels differing) | 0 | 0 | 0 |
| K4 no cars or people on the inputs | 0 | 0 | 0 |

- K2 and K3 pass trivially on a placeholder, because it is flat colour inside its own mask. On the painted
  cathedral they are real tests (K3 2.0%).
- **Not done:**
  - **The Bock casemates' cutaway** (a cut through rock). Its gallery data exists.
  - **The opening's own shadow** (the `?hour` part of K3). The shadow map still holds the whole building, so the
    opened interior is in shade at every hour. It was left out rather than faked. (Since 13 November the opening
    is lit by the sky only and takes no cast shadow: section 10.)
  - K7 is the owner's.

**Quotes (not approved, nothing committed, no pod):**

| Quote | Job | Expected | Worst case |
|---|---|---|---|
| q0012 | Cathedral interior, the first, alone: 1 view × 4 candidates | $0.24 | **$0.54** |
| q0013 | Palace, abbey and casemates, only after the cathedral is approved: 3 views × 4 candidates | $0.35 | **$0.90** |
| Total | | $0.59 | **$1.44** |

- Under the Phase 3 line ($8 cap, $0 spent). The earlier estimate was $1.21 expected, $1.88 worst case, for two
  views per landmark. There is one camera, so there is one view.
- Expected cost uses Phase 2's measured times: about 4 minutes of setup and 19 seconds a painting on one H100.
- **A risk to weigh before approving:** in Phase 2, v1's style model returned flat facades almost as it was given
  them. A cutaway interior asks the same model to invent rooms from a flat render. The cathedral alone ($0.54 at
  most) is the test of that.

## 6. What is left for G3

- **Richness against v1.** Closer, not there. Still plainer than v1: roofs (no chimneys or dormer windows beyond
  ACT's shapes, faint courses), no balconies or signs, flat-roof detail, bridges and viaducts unchanged, car parks
  without bays. The cathedral and other churches got house windows and shutters from the facade rule; since
  13 November they have church facades (section 10).
- **Palette, grade and ink:** one small change so far (saturation cap). The owner's eye at fixed views is the tuning.
- **Code vs AI night and golden hour comparison** (plan section 9): not done; no AI version exists.
- **Seasons:** the viewer has them from Phase 1 (`?season=`, `?snow`). Not tuned or reviewed in Phase 3.
- **Events as objects:** not started.
- **Cutaways:** the palace's and the abbey's paintings (no quote: q0013 was dropped, a fresh one comes later), the
  casemates' cutaway. The cathedral's painting is in the map, lit by the sky only (section 10).
- **Owner checks:** L2.5, L14.4, K7.

## 7. Open questions for the owner

1. **The look.** Is this the right direction, and what is most missing against v1?
2. **Rock** is drawn wherever the terrain is a cliff (60° or steeper with a 2.5 m drop), whatever OSM says. Right?
3. **Roof courses are larger than life** (0.45–0.5 m) and fade on foreshortened faces, to keep the shadow gate
   honest. Acceptable?
4. **Tile quality 96** for ground and transport: about 1.5 times their bytes. Fine for hosting?
5. **Landmark materials** are a hand-made data file (three buildings so far). Extend it to all landmarks?
6. **Tunnel view:** the graph's own Bock passages from OSM and the hand-modelled casemates are both drawn and
   disagree in height by up to 9 m. Show both, one, or align them?
7. **Tunnel view:** is the René Konen dip real, or an artefact of the graph's profile? Buses sink into the floor
   there.
8. **Tunnel view:** tubes are drawn whole, also beyond the area's outline. Clip them?
9. **Cutaways:** are the three cuts the right ones? The palace and abbey slices are large.
10. **Cutaways:** the interior is in shade at every hour until the opening's shadow is solved. Accept for now?
    (Answered on 13 November: "Light by sky only", section 10.)
11. **Cutaways:** while one is on, far zoom switches from the merged tiles to separate layers for the whole view.
    Accept, or switch cutaways off when zoomed far out?
12. **Quotes q0012 and q0013:** approve the cathedral first? (q0012 ran as q0014 and q0015, section 9; q0013 was
    dropped on 13 November, section 10.)

New tolerances added inside the new checks (none loosens a spec threshold; each is listed in its spec):
- Tunnel view: samples within 5 cm of a depth-tone step or of the portal line are set aside; vehicle boxes are
  grown by 1 px for edge rounding.
- Cutaways: pixels within 1 cm of the building's outside are neither required nor forbidden in the mask check; the
  mask probe is 7 cm; thicknesses are nominal (walls 0.8 m, roofs 0.4 m, slabs 0.3 m).

## 8. How to look

```sh
export ISOLUX_DATA=/Users/amirdaraee/00/projects/isometric-luxembourg/data
.venv/bin/python -m v2.view test          # http://localhost:5174/   (Ctrl-C stops it)
# add ?xray for the tunnel view, ?cutaway for the cutaways, ?hour=21.3 or ?hour=23.25 for golden hour and night
# the painted cathedral: http://localhost:5174/?cutaway=cathedral&x=60290&y=32990&z=2&hour=13&date=2026-06-24
```

## 9. The cathedral cutaway: first painting test (10 November), free fixes, second run, the light check, and into the map (13 November)

Branches `v2-phase3-cathedral` to `v2-phase3-cathedral4`, into `v2`. **Spent: $0.4256** (the first run) **and
$0.4672** (the second). Everything else cost $0. **The second run's `cathedral-open_1` is in the map since
13 November, taken on the owner's eye** (the last part of this section, "In the map"). The parts before it are
kept as they were written, when no painting had passed.

### The first run

- **Quotes.** q0012 (an H100, community cloud) was approved, but no H100 was free. Asked which GPU to use, the
  owner answered "A100 SXM, secure (Recommended)". q0012 was released unspent. q0014 replaced it: A100 SXM, secure
  cloud, $1.79/h, cap 0.25 h, worst case $0.45. The owner approved it.
- **Pod** `0r548l7stsvho6`, terminated. Ledger spend **$0.4256** (846 s). RunPod's balance fell by about $0.38; its
  billing line was not yet published, so the run is not reconciled yet.
- **Times, measured:** ssh after 128 s; setup done 497 s after the pod was created (the 56 GB model download is
  most of it); model loaded in 267 s; 23 s per painting.
- **The pod reached its time cap after 3 of 4 paintings.** `cathedral-open_1` was never painted. The quote had
  assumed Phase 2's 4 minutes of setup, measured on a pod that already held the model.
- Paintings: `<data>/v2/test/bakeoff/cutaways/painted_run1/`. Numbers: `v2/docs/results/cutaway_K1_run1.json`.
  Sheets: `v2/docs/img/test_cutaway_cathedral_candidates_run1.jpg` (the three candidates) and
  `test_cutaway_cathedral_paint_input_run1.jpg` (what the painter was given).

### What came back

- **The model paints a real interior** in the ink style: Gothic arches, stained glass, pews, a chequered floor. The
  Phase 2 risk (it returns the flat render as given) did not happen.
- The owner looked at the candidates on 13 November 2026 and said the interior style "looks good".
- **No candidate passes.** The table gives each check as first measured and as measured after the fixes below.

| Check (limit) | cathedral_0 | cathedral_1 | cathedral-open_0 |
|---|---|---|---|
| K1 section outline within 1 px (≥ 95%) | 98.8% | 98.4% | 99.2% |
| K2 interior pixels outside the mask (0) | 0 | 0 | 0 |
| K2 mask covered (≥ 99.5%), first measure | 97.5% | 99.7% | 95.8% |
| K2 mask covered, corrected measure | **99.997%** | **100%** | **99.97%** |
| K3 faces of one kind, turned different ways (≤ 5%) | 18.2% | 34.6% | 19.5% |
| Light across a face (≤ 5%), first measure | 96% | 213% | 281% |
| Light across a face, corrected: walls / roof / floor | 32% / 15% / 11% | 28% / 20% / 6% | 36% / 18% / 13% |
| Lines kept (≥ 95%; not in the spec) | 91.8% | 93.0% | 91.4% |
| of these, the section's lines | 99.9% | 98.6% | 97.3% |
| of these, the placeholder's own lines | 84.5% | 88.1% | 86.1% |
| K4 cars or people | 0 | 0 | 0 |

### What failed, why, and what was changed

1. **Coverage (K2).** The reported cause, unpainted strips at the opening's edge, was wrong. I measured where the
   "uncovered" pixels are: in `cathedral_0`, 819 of 900 are on the floor, half of them more than 23 px from the
   edge, and 10 are within 3 px of it. They are the **light squares of the chequered floor**, whose colour is within
   the tolerance of paper. The check called a pale floor slab unpainted.
   - Fix: a blank is a patch, not a pixel. A mask pixel is unpainted if it has the colour of paper, or of the
     painting's own background (two of the three paintings came back on white, not on paper), and lies in such a
     patch that holds a 7 × 7 px square (0.9 m). Pixels outside the mask count as blank for the patch, so a blank
     strip along the edge is found at any width.
   - The 99.5% limit is unchanged. All three paintings now pass K2.
   - One input was also changed: the "opening cleared" input now keeps the section (the cut faces), so the
     opening's rim is given to the painter. In `cathedral-open_0`, 99 section pixels had been left pale.
   - New tolerance: the 7 px patch. A pale slab lying on the very edge of the opening still counts as blank
     (0.2% in the unit test's worst case).
2. **Light across a face.** The old check fitted a plane to a face's luminance. A chequered floor, pews on one
   side or a window read as light.
   - Fix: light is measured on one material. The face's material is the colour of its light pixels, brightness
     set aside. In every 16 px square (2 m, every 4 px) that is at least two fifths that material, the lit level is
     the 90th percentile of the material's luminance. The result is the largest fall of that level between two
     squares. The limit stays 5%, K3's own.
   - Proved on synthetic images (`test_light_across_a_face_measures_light_not_what_is_drawn_on_it`): a flat face,
     a chequer, a navy chequer, lozenges, joints and a soft-edged chequer measure under 1%, also with pews
     standing on them. Every one of them fails with a gradient (40% and 10% from side to side) and with a cast
     shadow (6.5 m and 3.5 m across).
   - On the three real paintings it still fails all three. `cathedral_1` fails on the floor (5.7%), the roof
     (20%) and the walls (28%).
   - **Limits, stated in the code:** a shadow narrower than about 2.5 m is not measured (a thin shadow beside a
     pew). A shadow drawn in another colour than its surface (blue on cream stone) counts as another material.
     In `cathedral_1` the dark floor is navy, so this check does not catch it as shade; the prompt now forbids it.
   - The floors of `cathedral_0` and `cathedral-open_0` look evenly lit and still measure 11% and 13%. In
     `cathedral_0`, nine tenths of the floor's squares lie within 3.5% of each other. The extremes are where the
     painter drew the foot of the wall on what the model calls floor (a darker stone of the same colour), and
     beside pews. So this check can still fail an evenly lit floor for what is drawn at its edges.
   - The walls measure 28–36%. I did not look into each wall square; the painter draws arches and vaults in
     several tones of stone.
   - New tolerances: the 16 px square, the 4 px step, chroma within 0.03, the two-fifths share, the 90th
     percentile. No painting's verdict depends on them: all three fail at every setting I tried.
3. **K3** (unchanged, not loosened). It compares the median luminance of the inside walls turned different ways.
   In these paintings the median wall pixel is dark (about 90 of 255; the stone is about 210): more than half of
   each wall is window or ink. So K3 measures how much glass each wall has. The prompt now asks for narrow
   windows and the same pale sandstone on every wall.
4. **The prompt** (`v2/bakeoff/cutaway_paint.py`). It now asks for the interior "as a flat colour drawing", "lit
   evenly from every side, like a diagram", a pale floor "from edge to edge, also under and beside the pews and
   the columns", and "No cast shadows, no dark floor, no dark corners, no beams of light". Its effect is not known
   until a run.
5. **Lines kept.** This check is not in the spec. The lines that go missing are not the section's (97–100% kept;
   K1 covers them and passes). They are the placeholder's own construction lines: the floor against the wall
   (66–69% kept, the pews stand in front of it), wall corners (87–97%), the roof against the wall (82–92%). The
   placeholder is a hollow shell with nominal walls, so a painted interior legitimately covers these.
   - Not changed. The rule still fails all three. The numbers are now reported apart. See open question 13.
6. **Time.** The job is planned again from the measured times: 128 s to ssh, 62 s preflight and uploads, 307 s
   more of setup, 289 s model load, 4 × 23 s painting, 30 s to bring the results back and terminate: **908 s
   (15.1 min)**. The new cap is 0.45 h (27 min), 75% over that.
   - Still four candidates: two inputs × two seeds. In the first run the same seed gave nearly the same painting
     from both inputs, so the four now have four different seeds (1867–1870).
7. **The compose step.** `python -m v2.bakeoff adopt K1` puts the best passing candidate, cut to the mask, into
   `v2/data/structures/cutaway_paintings/`. The cutaway layer then draws it in place of the placeholder at the
   next build, and gates K1–K6 run on the painted tiles.
   - Refused while no candidate passes, so the placeholder stays today.
   - Only colour inside the opening changes. Depth, normals, ids and the mask stay the model's.
   - Tested with a synthetic painting on the real cathedral: 33,325 of 33,325 opening pixels painted, each from
     its own map pixel; 0 pixels changed outside the opening; 0 changes to depth, normals, ids or kinds; the
     painter's input stays the placeholder. Not looked at in the browser.

### The new quote (approved and run on 13 November: see "The second run")

| Quote | Job | Expected | Worst case |
|---|---|---|---|
| q0015 | Cathedral interior, second run: 1 view × 4 candidates, A100 SXM, secure cloud | $0.57 | **$0.99** |

- The A100 SXM's secure price is **$2.19/h** today (read 13 November; it was $1.79 on 10 November).
- Expected: 0.26 h. Worst case: the 0.45 h cap.
- Phase 3 line: $8 cap, $0.4256 spent, q0013 ($0.90) and q0015 quoted and not approved.
- **A risk to weigh:** the walls failed K3 and the light check by a wide margin, and the only lever tried is the
  prompt. A second run may bring better candidates and still no pass.

### Gates after the change

The cutaway layer's code changed, so its stage and everything after it were built again on the test area:
see `v2/docs/results/g3_test.json`. The tiles are identical to the build before (only `index.json` gained a field).

### Open questions added

13. **Lines kept:** make the gate "the section's lines" (K1, the spec's own check) and only report the
    placeholder's lines? Today's rule would fail any interior with pews or columns in front of a wall.
14. **K3 on a painted wall** compares medians, so it measures window area. Keep it as it is and ask the painter
    for less glass (done in the prompt), or define K3's "material" for paintings as the stone?
15. **The light check's limits:** it misses thin shadows and shadows drawn in another colour, and it can fail an
    evenly lit floor for a wall's foot or a pew drawn at its edge. Accept it as a gate with K7 (your eye) as the
    last check, or make it a reported number?
16. **GPU for the second run:** the secure A100 SXM is now $2.19/h. The community A100 SXM is $1.39/h (worst case
    about $0.63) if one is free. Quote q0015 is for the secure one, as last time.
17. **The chequered floor and the pews** are the painter's invention from my prompt, not from a reference of the
    real cathedral. Keep them?

### The two checks corrected (13 November, $0, before the second run)

The owner's answer to questions 13 and 14, on 13 November 2026: "Correct both, free (Recommended)". Both were
changed and committed before the second run, so the run is judged by definitions fixed in advance.

- **K3 on a painting measures the wall's stone only.** The material of a face is the colour of its light pixels,
  brightness set aside. Glass is another colour and is left out. Ink is left out: a pixel darker than one of its
  eight neighbours by a line step (12). Stone in shade keeps its colour and stays in. The limit is still 5%.
  - A side of a wall with under 150 px of stone to measure fails, so a wall cannot escape by having no stone.
  - Proved on synthetic walls (`test_k3_on_a_painting_measures_the_stone_not_the_glass_or_the_ink`): one wall 70%
    glass, the other 20%, the stone evenly lit: the old measure gives over 15%, the new one under 1%, a pass. The
    stone of one wall darker by 10%, 20% or 40%: fails, at that number. A whole wall in shade: fails. 3%: passes.
  - Limit: a shade drawn in another colour than the stone's is another material and is not measured here.
  - The built gate (`check_cutaways`, K3) uses the same measure on a landmark whose interior is painted. On the
    placeholders it is unchanged; all three still measure 0%.
- **Lines kept gates the cut's outline.** The gate is the share of the section's lines with a drawn step within
  1 px, at 95%. The placeholder's own lines (floor against wall, wall corners, roof against wall) are reported.
- Not changed: the light-across-a-face check, K1, K2, K4, the no-baked-light rule.

The three paintings of the first run, measured again (`v2/docs/results/cutaway_K1_run1.json`):

| Check (limit) | cathedral_0 | cathedral_1 | cathedral-open_0 |
|---|---|---|---|
| K3, every pixel of the wall (the old measure) | 18.2% | 34.6% | 19.5% |
| K3, the stone only (≤ 5%) | **12.2%** | **13.8%** | **10.7%** |
| Share of the wall that is stone | 21% | 27% | 21% |
| Lines kept, the section's (≥ 95%) | 99.9% | 98.6% | 97.3% |
| Lines kept, the placeholder's (reported) | 84.5% | 88.1% | 86.1% |
| Light across a face: walls / roof / floor (≤ 5%) | 32% / 15% / 11% | 28% / 20% / 6% | 36% / 18% / 13% |

- The lines gate now passes on all three.
- K3 still fails on all three, by less. The stone of the short wall that faces south-east is darker than the
  other two walls' (about 175 to 180 of 255 against 185 to 200). That is a painted tone difference between walls, which
  is what K3 is for.
- So no first-run painting passes with the corrected checks: K3 and the light check both fail.

### The second run (13 November)

- **Approval.** Asked "Quote q0015: second cathedral cutaway run on RunPod, A100 SXM secure, 4 candidates, expected
  $0.57, worst case $0.99 (Phase 3 has $7.57 of $8 left). Approve it?", the owner answered on 13 November 2026:
  "Approve, run after the check fixes (Recommended)". q0013 is not approved.
- **Before the pod:** the check fixes were committed (`9d01ea9`); the live price was $2.19/h, as quoted; the cap was
  1,592 s, which at $2.2105/h (GPU and disk) is $0.98.
- **Pod** `1zj2z6jzs0dz39`, terminated. It ran once, finished, and made all four paintings.
- **Spend: $0.4672** (761 s), against $0.57 expected and $0.99 worst case.
- **Reconciled.** RunPod's line for the first run is now published: $0.4258 billed, $0.4256 in the ledger. The
  second run's line is not published yet; RunPod's balance fell by $0.4663 for it. All pods together: $4.6062 by
  the balance, $4.6088 in the ledger. Recorded in the ledger.
- **Times, measured:** ssh after 23 s (128 s last time); model loaded in 279 s; 21.8 s per painting; 12.7 minutes
  in all (15.1 planned).
- Paintings: `<data>/v2/test/bakeoff/cutaways/painted/`. Numbers: `v2/docs/results/cutaway_K1.json`. Sheets:
  `v2/docs/img/test_cutaway_cathedral_candidates.jpg` (the four candidates) and
  `test_cutaway_cathedral_paint_input.jpg`.

**No candidate passes.** All four fail the light-across-a-face check; two also fail K3.

| Check (limit) | cathedral_0 | cathedral_1 | cathedral-open_0 | cathedral-open_1 |
|---|---|---|---|---|
| Seed | 1867 | 1868 | 1869 | 1870 |
| K1 section outline within 1 px (≥ 95%) | 99.2% | 98.8% | 99.2% | 97.7% |
| K2 interior pixels outside the mask (0) | 0 | 0 | 0 | 0 |
| K2 mask covered (≥ 99.5%) | 100% | 99.997% | 100% | 100% |
| K3, the stone only (≤ 5%) | **11.9%** | 3.5% | **24.8%** | 2.1% |
| K3, every pixel (the old measure, reported) | 27.6% | 33.9% | 3.5% | 45.1% |
| Light across a face, walls (≤ 5%) | **40.1%** | **23.5%** | **45.5%** | **15.8%** |
| Light across a face, roof (≤ 5%) | **11.5%** | **20.5%** | **40.3%** | **13.2%** |
| Light across a face, floor (≤ 5%) | **10.7%** | **7.9%** | **12.2%** | **17.7%** |
| Lines kept, the section's (≥ 95%) | 97.5% | 97.5% | 99.5% | 99.9% |
| Lines kept, the placeholder's (reported) | 86.1% | 81.2% | 95.2% | 87.5% |
| K4 cars or people (0) | 0 | 0 | 0 | 0 |
| An interior was painted | yes | yes | yes | yes |
| Verdict | fail | fail | fail | fail |

- The two check corrections did what they were for. The lines gate passes on all four. K3 passes on two, and on
  those two the old measure would have said 34% and 45%.
- What stops every candidate is the light check, by a factor of 1.6 to 9 over its limit.

**What I see in each** (looked at one by one, at four times the size):

- `cathedral_0`: pointed arches, tall blue windows with plain panes, a pale chequered floor, two blocks of
  brown pews. The arches are drawn in two tones of stone. No cast shadows on the floor, no dark floor, no people.
  The pews at the lower edge are cut through by the opening's edge.
- `cathedral_1`: the weakest. The walls are shaded: a darker ochre inside each arch and under the vault. There is
  a dark arched doorway. The pews are a jumble of dark red blocks with near-black gaps, and the floor is broken
  paving, not a chequer. No people.
- `cathedral-open_0`: bright stained glass in red, cyan and orange, a clean pale chequer, few pews. The left wall
  is a visibly darker yellow than the right one, which is what K3 measures (24.8%). No people.
- `cathedral-open_1`: the cleanest. Even cream walls and vault drawn in line, navy windows with coloured panes, a
  red door, two blocks of pews, a regular pale chequer from edge to edge. I see no cast shadow, no dark corner
  and no shading from one side. A slightly darker band runs along the foot of the walls. No people.
- No painting has a dark floor, a beam of light, a person or a vehicle. The new prompt removed the navy floor of
  the first run. Odd objects: the dark doorway in `cathedral_1`, the red door in `cathedral-open_1` (neither is in
  the model).
- Outside the opening the painter again drew what it was not asked for (pews spilling past the wall in
  `cathedral_0`, a beige ground slab in `cathedral_1`). The mask cuts all of it away.

**Not in the map.** `python -m v2.bakeoff adopt K1` refuses ("the placeholder stays"). Nothing was rebuilt, and no
viewer screenshot was taken, because there is nothing new to show. `release/current.json` is the A build
`e1f764e945d7`, unchanged.

**The light check is now the open point.** `cathedral-open_1` passes every other check and looks evenly lit to
me, yet measures 13% to 18%. I did not look into where its squares differ, and did not change the check: its
definition was fixed before the run. Its known limits are in question 15, which is still open.

### Open questions after the second run

13 and 14 are answered (the corrections above). 15, 16 and 17 stay open. New:

18. **The light check** (question 15 again, now the only thing between `cathedral-open_1` and the map): look at
    `cathedral-open_1` yourself. If it is evenly lit to your eye, should the light check become a reported number,
    with K3 and your eye (K7) as the gates? I would first measure, at $0, where it differs on this painting.
19. **q0013** (palace, abbey, casemates, $0.90 worst case): I recommend not approving it yet. Its quote is for an
    H100 on the community cloud at Phase 2's times, and no painting has passed for the cathedral, which the spec
    asks for first (rule 6).
20. **A third cathedral run** is not quoted. It makes sense only after question 18 is settled: the prompt has
    done what it can for floors and shadows, and two of four candidates already pass K3.

### The light check looked into (13 November, $0)

Branch `v2-phase3-cathedral3`. **Spent: $0.** No pod, no quote. **The painting is not in the map.**

The owner's choice on 13 November 2026, asked what should happen next: "Investigate the check, free
(Recommended)", described as "I measure where the light check differs on this painting. If it is drawn detail, I
fix the check at its cause and put the painting in the map; if it is real shading, I report back."

**The short answer.** On `cathedral-open_1` the light check was reacting to drawn detail and to one misplaced
region, not to light. I fixed the check at those causes. The corrected check still fails the painting (walls
8.5%, vault 6.0%, floor 9.9%; limit 5%), so it is not adopted. What is left is mostly detail the check still
cannot tell from the surface, plus a small real shade on one wall that is under the limit by itself.

**What the old numbers were** (`v2/docs/img/test_cutaway_cathedral_light_open1.jpg`, left panel; levels are
luminance, 0 to 255):

| Face | Old result | Darkest squares | Lightest squares | Kind |
|---|---|---|---|---|
| Walls | 15.8% | 203: the plain panel of the short wall | 242 and 238: squares that hold a white window sill | drawn detail |
| Vault | 13.2% | 200 to 202: plain webs | 231 and 223: squares that hold the pale ribs | drawn detail |
| Floor | 17.7% | 206: the wall under the left window, drawn about 20 px (2.5 m) below the model's floor line | 250: a highlight at a pew's edge | misplaced region, drawn detail |

- The old check took the lightest tenth of each square as the surface's lit level. That is right for a pattern
  (a chequer shows its light tile in every square). It is wrong where something lighter than the surface is drawn
  on it in some squares only: a sill, a moulding, a rib.
- On the floor, 88% of the squares were already within 5% of the lightest one. The chequer itself is even.

**What I measured apart from the check**, on plain wall only (pixels inside a fill, away from every line):

| Place | Luminance |
|---|---|
| Short wall between the two shafts, top | 203 |
| Short wall, middle | 206 |
| Short wall, foot | 207 |
| Long wall, first bay and the band under the windows | 211 (208 to 212) |

- **This is real shading, and it is small.** The short wall is 2% darker than the long wall (K3 measured 2.1%),
  and it darkens by 2% from its foot to its top. Its darkest patch against the long wall is 3.9%. All under 5%.
- I found no cast shadow, no dark corner and no dark floor.

**The check, corrected** (`light_across` in `v2/bakeoff/cutaway_paint.py`; the limit is still 5%):

- **The surface tone.** Per face, the luminance that most of its material is drawn in (within 5%). On a
  two-tone pattern it is the lighter tone, if that is at least half as common as the darker.
- **Lighter detail.** In a square where at least a tenth of the material is at the surface tone, what is lighter
  than that tone's band is a thing drawn on the surface. The square's level is the lightest tenth of the rest.
- **A square without the surface tone** is measured as before, by its lightest tenth. So a gradient, a cast
  shadow, a dark corner or a wall in a darker tone is measured as before.
- **A wall drawn past the model's line.** A square that does not hold its own face's tone, is at the
  neighbouring face's tone, and joins that face, is measured with that face.
- **Ink is left out**, as in K3: a pixel darker than a neighbour by a line step.
- New tolerances: the tone band is the limit itself (5%); "a tenth" is the same tenth as the lit level's; "half
  as common" for the lighter tone of a pattern.

**Its power, on synthetic images** (`v2/bakeoff/tests/test_bakeoff.py`):

- All earlier cases hold: six patterns evenly lit measure under 1%; each fails with a gradient of 40% or 10% and
  with cast shadows 6.5 m and 3.5 m across.
- New, passing: a wall with pale shafts, a white sill and a darker plinth band; a vault with pale ribs; a wall
  drawn 0.75 m and 2.5 m below the model's line. The old measure reads over 5% on the first two.
- New, failing: each of those with a gradient (40%, 10%, across or down), a cast shadow, half the wall 12%
  darker, a beam of light; the wall's foot strip darker than the wall (7%, 15%, 30%); the wall's tone on the floor
  away from the wall; a floor fading to the wall's tone at its foot (a dark corner).
- **Limits, stated in the code and tested:**
  - A thing drawn in a tone within 5% of the surface's (a pilaster 4% paler than its wall) is not told from the
    surface, and counts.
  - On a pattern, a shade exactly as deep as the pattern's contrast (within 5%) is measured while it covers the
    lesser part of the face. It reads as the pattern when it covers most of it (four fifths in the test).
  - As before: a shade narrower than 2.5 m, and a shade in another colour, are not measured.

**All seven paintings, old and corrected** (walls / vault / floor; limit 5%):

| Painting | Old | Corrected | Light check | Other failing checks | Verdict |
|---|---|---|---|---|---|
| Run 1 `cathedral_0` | 32% / 15% / 11% | 27.6% / 21.9% / 7.6% | fails | K3 12.2% | fail |
| Run 1 `cathedral_1` | 28% / 20% / 6% | 27.6% / 24.5% / 3.9% | fails | K3 13.8% | fail |
| Run 1 `cathedral-open_0` | 36% / 18% / 13% | 29.5% / 22.2% / 8.3% | fails | K3 10.7% | fail |
| Run 2 `cathedral_0` | 40.1% / 11.5% / 10.7% | 36.4% / 6.4% / 9.0% | fails | K3 11.9% | fail |
| Run 2 `cathedral_1` | 23.5% / 20.5% / 7.9% | 23.4% / 21.6% / 7.9% | fails | none | fail |
| Run 2 `cathedral-open_0` | 45.5% / 40.3% / 12.2% | 47.6% / 9.1% / 9.0% | fails | K3 24.8% | fail |
| Run 2 `cathedral-open_1` | 15.8% / 13.2% / 17.7% | **8.5% / 6.0% / 9.9%** | fails | none | fail |

- **No verdict moved.** The visibly shaded paintings fail as before, on their walls, by 23% to 48%.
- Two single faces moved a lot, and I checked why:
  - Run 1 `cathedral_1`, floor, 6% to 3.9%: the old excess was a highlight. Its dark floor is navy, another
    colour, which this check never measured (a known limit). Its walls and vault still fail, and K3 fails.
  - Run 2 `cathedral-open_0`, vault, 40.3% to 9.1%: the dark ochre squares in the vault's region are now
    measured with the walls, whose surface tone in that painting is that ochre. The walls measure 47.6%.

**What still fails `cathedral-open_1`** (the right panel of the image):

| Face | Corrected | Darkest | Lightest | What it is |
|---|---|---|---|---|
| Walls | 8.5% | 204: the short wall's panel | 222 to 223: shafts and jambs drawn 4% to 5% paler than the wall | detail within 5% of the wall's tone (the first limit above), on top of the short wall's real 2% to 4% |
| Vault | 6.0% | 199: two webs | 211 to 212: other webs, next to the ribs | webs drawn in slightly different tones |
| Floor | 9.9% | 223 to 231: a handful of squares at the foot of the left wall that mix wall, pew and a little floor | 247: the lightest tiles | the misplaced wall again, where a square holds a little floor; 90% of the floor's squares are within 3.5% |

- I stopped here. Passing this painting would need one more rule (a thing narrower than a square is detail even
  when its tone is near the surface's). I could not define that rule without also weakening the check on
  chequers, whose tiles are as narrow as a shaft. Adding it only to pass this painting would be tuning.
- Seventeen squares in the floor's region are now measured with the wall, as intended (green in the image).

**Nothing else changed.** No painting was adopted (`python -m v2.bakeoff adopt K1` still refuses). The cutaway
layer was not rebuilt. No viewer screenshot was taken. `release/current.json` is the A build `e1f764e945d7`.
Results: `v2/docs/results/cutaway_K1.json` and `cutaway_K1_run1.json` (both measured again with the corrected
check).

**Still not verified for a painted cutaway:** the compose step in the browser, night windows on the cut
building, and the interior under the viewer's light. They need a painting in the layer.

**The painter's inventions in `cathedral-open_1`**, not in the model: a red door in the long wall, two blocks of
pews, the chequered floor, shafts and capitals, stained glass.

### Open questions after the light check

15, 16 and 17 stay open. 18 is now this:

21. **`cathedral-open_1`:** by direct measure its plain walls differ by 2% to 4%, under the limit. The corrected
    check still reads 6% to 10%, from pale shafts, webs and a handful of squares at a wall's foot. Three ways on:
    - keep the check as the gate and paint again (a third run is not quoted; the prompt could ask for shafts and
      walls in one tone);
    - make the light check a reported number for this landmark and gate on K3 (2.1%) and your eye (K7);
    - have me try the width rule, with the risk named above.
22. **The short wall's shade** (2% darker, 4% at its top): acceptable in the map if the painting is taken?


### In the map (13 November, $0)

Branch `v2-phase3-cathedral4`. **Spent: $0.** No pod, no quote. **The painting is in the map.**

**The owner's decision** (question 21), 13 November 2026. Asked "The cleanest cathedral painting
(cathedral-open_1) still fails the corrected light check (6-10% against 5%) because of stone detail drawn in
several tones; its real shading on plain wall is 2-4%. Which way on?", the owner answered: "Take it on my eye
(Recommended)". That option read: "Put cathedral-open_1 into the map, free. For painted cutaways the light check
becomes a reported number; wall tone (2.1%), outline and no-people checks stay as gates. I show you the viewer by
day and night".

**The rule, as changed. Nothing wider.**

- For a painted cutaway interior, light across a face is a reported number. It is still measured for every
  candidate and written to the results and to the adopted painting's record, with its 5% limit.
- The gates stay: K1 (the section's outline and lines), K2 (nothing outside the mask, the mask covered), K3 (wall
  tone on the stone, 5%), K4 (no vehicles, no people), K5, K6.
- **K7, the owner's eye, is now a recorded gate.** `v2/data/structures/cutaway_acceptances.json` holds, per
  landmark: the job, the run, the candidate, the hash of that candidate's file, the question, the owner's words
  and the date.
- `python -m v2.bakeoff adopt K1` takes the candidate the owner accepted. It refuses a candidate that fails a gate,
  and one without a recorded acceptance of that very file. The build refuses a painting whose record lacks the
  candidate, the run or the acceptance.
- The no-baked-shadow rule of every other layer is untouched (L5.1: 0 of 226 materials over 5%, worst 4.0%, as
  before).
- **One consequence to know.** Without the light check, the second run's `cathedral_1` also passes the gates
  (K3 3.5%). It is the visibly shaded one (light 23.4%). Only K7 keeps it out: `adopt K1 --candidate cathedral_1`
  is refused because no acceptance of it is recorded.

**Adopted:** `cathedral-open_1` of the second run (q0015, seed 1870, pod `1zj2z6jzs0dz39`), cut to the mask:
`v2/data/structures/cutaway_paintings/cathedral.png` (99 KB) and `cathedral.json` (its record).

| Check of the candidate | `cathedral-open_1` | Limit | Kind |
|---|---|---|---|
| K1 section outline within 1 px | 97.7% | ≥ 95% | gate |
| K2 interior pixels outside the mask | 0 | 0 | gate |
| K2 mask covered | 100% | ≥ 99.5% | gate |
| K3 wall tone, the stone only | 2.05% | ≤ 5% | gate |
| K3 sides too small to measure | 0 | 0 | gate |
| Lines kept, the section's | 99.9% | ≥ 95% | gate |
| K4 vehicles, people | 0, 0 | 0 | gate |
| An interior was painted | yes | yes | gate |
| K7 the owner's eye | "Take it on my eye (Recommended)", 13 Nov 2026 | recorded | gate |
| Light across a face: walls / vault / floor | 8.5% / 6.0% / 9.9% | 5% shown | **reported** |

**Rebuilt** for the test area: the cutaway layer, the release and every check after them (`python -m v2.build test
g3`). **56 of 56 stages, 248 gates, 0 fail.** No threshold was changed. Release `f39c120ae255`.

| Gate on the painted tiles (cathedral) | Result | Limit | With the placeholder |
|---|---|---|---|
| K1a cut outline within 1 px | 97.2% | ≥ 95% | 99.07% |
| K1b cut and inside pixels outside the model | 0 | 0 | 0 |
| K2a painted interior pixels outside the opening mask | 0 | 0 | 0 |
| K2b mask covered | 100% | ≥ 99.5% | 100% |
| K2c, K2d, K2e the mask against the model and the paint input | 0; 99.997%; 0 | 0; ≥ 99.5%; 0 | the same |
| K3 wall tone on the stone | 2.0% | ≤ 5% | 0% |
| K3 sides too small to measure (new gate) | 0 | 0 | not run |
| K4 vehicles / people, on 6 paint inputs and cutaway tiles | 0 / 0 (highest score 0.014 / 0.008) | 0 | 0 / 0 |
| K5a, K5b, K5c depth | 0.5 cm; 0; 0 | ≤ 1 cm; 0; 0 | the same |
| K6b cutaway pixels where layer 5 shows another surface | 0 | 0 | 0 |
| In the browser: K6v off after on, 13:00 and 23:00 | 0, 0 | 0 | 0, 0 |
| K2v interior pixels outside the tiles' mask | 0 of 31,208 | 0 | 0 of 31,208 |
| K2v-frame, K2v-colour | 0 of 1,920,000; 0 of 788,607 | 0 | the same |
| K5v vehicles, labels | 0 of 174,232; 0 of 4,248 | 0 | the same |

- Every other number of the g3 set is the same as before, to the last digit, apart from the three speed
  measurements (first view 0.096 s, panning 91 fps and 92 fps in tunnel view).
- K1a fell from 99.07% to 97.2%: the painter's line along the cut is a little softer than the code's.

**Looked at in the viewer** (headless Chrome on this laptop, 1600 × 1000, 24 June). Sheets:
`v2/docs/img/test_cutaway_cathedral_map.jpg` (day, golden hour, night, and the cutaway off) and
`test_cutaway_cathedral_map_wide.jpg` (in place in the map, tunnel view, far zoom).

| What | Result |
|---|---|
| Cutaway off, this build against the build before (`e1f764e945d7`): pixels that differ | **0 of 1,600,000** in each of 6 frames: day and night at 1:1 and 2:1, far zoom, tunnel view |
| Opening pixels in view (1:1, unlit colours) | 35,545 |
| of these, exactly the painting's colour at its own map pixel | 31,208 |
| of these, hidden by a tree or a nearer building (same as with the cutaway off) | 4,337 |
| of these, anything else (a gap, a wrong colour) | **0** |
| The painting moved by 1 px any way: pixels that still match | under 2,400 (so it is not off by one) |
| Pixels the cutaway changes outside the cathedral's own outline (halo, bleed onto neighbours) | **0** |
| Pixels it changes outside the opening, inside the outline | 344: the ink line of the cut's rim on the kept shell, within 2 px of the opening. The placeholder had the same |
| Tunnel view with the cutaway on: pixels the cutaway changes | 31,564; it shows through the fade |

**The light on the interior** (lit level against the unlit colour, pale stone only):

| Hour | Walls | Vault | Floor | Kept outside stone, median |
|---|---|---|---|---|
| Day, 13:00 | 0.48 | 0.48 | 0.49 | 0.85 |
| Golden hour, 21:18 | 0.80 | 0.75 | 0.82 | 0.84 |
| Night, 23:15 | 0.28 | 0.24 | 0.30 | 0.31 |

- **By day the interior is in full shade**, at half its painted brightness. The cream stone reads grey-mauve and
  the pale chequer reads grey. It is legible, but dull beside the sunlit towers, and in the wide shot the opening
  is a dark hole. This is the missing shadow of the opening (question 10), not the painting.
- **At golden hour it is as bright as the outside** and warm. This is the hour at which it reads best. The earlier
  statement "in shade at every hour" is true of the sun's shadow; at 21:18 there is almost no direct sun left, so
  inside and outside are lit alike.
- **By night** it is a dim blue room, as dark as the walls outside. Nothing in it glows.
- **Night windows.** The windows that stood in the removed slice are not lit. The kept ones (towers, apse, the
  wings) are lit as before. The painted stained glass does not glow: it is colour, not a window of layer 10.

**What looks wrong, said plainly:**

- **Outside and inside disagree.** The kept outside of the cathedral has the facade rule's house windows with red
  shutters, lit like a block of flats at night. Next to it the interior shows tall pointed stained-glass windows.
  This is the most visible fault, and it is the outside's (section 6), not the painting's.
- **The pews are too big.** Each block is four or five benches, each several metres long and about as tall as a storey
  of the houses beside it. A nave of this size would hold many more, smaller rows.
- **The red door** is not in the model. In the map a tree stands in front of it; a few red pixels show.
- **Trees hide the lower right** of the opening: one block of pews and the door. About 2,100 of the opening's
  pixels are behind trees, 2,200 behind nearer buildings.
- **The interior is softer than the code art.** Its lines are smoothed where the code's are hard-edged. At 2:1
  it shows; at 1:1 it does not.
- **The opening is small:** 27 m by 20 m of one nave bay, seen from the east. No columns, no aisles, no choir.
- **Far zoom.** With the cutaway on, the view leaves the merged far tiles for the separate layers (question 11):
  914,742 of 1,600,000 pixels change, most by 4 of 255, and 31,816 by more than 30, nearly all outside the
  cathedral. The cathedral itself reads as a dark notch with blue windows.
- Seams: none found. The cut's red-brown rim is continuous, and the painting meets it without a gap.
- Not from this change: at the area's west edge a red-roofed block stands half outside the area with a dark sliver
  above it. It is there with the cutaway off too.

**Stopped afterwards:** both viewers and the browser. Nothing is left running.

**Not verified:** on a phone or with a real GPU window (headless only); with the simulation running (frames were
taken with `nosim`); the other seasons and snow on the painted interior; the palace's and the abbey's cutaways
beside it, beyond the gates.

### Open questions after the painting went in

21 is answered (taken on the owner's eye). 22 is answered by the same choice (the short wall's 2% to 4% shade is
in the map). 15, 16 and 17 no longer decide anything for the cathedral.

23. **K7 at fixed views.** You accepted the painting from its sheet. Look at it in the viewer by day, golden
    hour and night (section 8). If it does not hold up, removing `cutaway_paintings/cathedral.*` and the
    acceptance brings the placeholder back at the next build.
24. **The interior in shade by day** (question 10 again, now with a painting): accept, or have the opening lit?
    A cheap honest option is to light the opening's faces by the sky only (no sun shadow) at every hour, which is
    what golden hour looks like now. It needs your decision, since it is a light rule.
25. **The cathedral's outside** (house windows, shutters): fix it in code before the other landmarks are painted?
    It is free, and it is the most visible fault next to the painted interior.
26. **q0013** (palace, abbey, casemates): still not approved, and it should not be approved as written. It is
    quoted for a community H100 at Phase 2's times. A correct quote would be for the A100 SXM on the secure cloud
    ($2.19/h and $0.02/h disk when last read; the live price is read again first), at the second run's measured
    times: 23 s to ssh, about 6 minutes of setup, 279 s to load the model, 22 s a painting. For the palace and the
    abbey, 2 views × 4 candidates: about 14 minutes, expected about $0.52, worst case about $0.91 at the same
    75% margin. The casemates cannot be in it: their cutaway and paint input are not built. Each landmark also
    needs its own prompt (only the cathedral's exists), and both have floor slabs, which the painter has not been
    tried on. I recommend deciding 23 to 25 first. Phase 3 has $7.11 of $8 left.


## 10. Sky light in cutaways, church facades, q0013 dropped (13 November, $0)

Branch `v2-phase3-facades`, into `v2`. **Spent: $0.** No pod, no quote made, none approved.

The owner decided three things on 13 November 2026. Each is done as decided and nothing wider.

| Question | The owner's words | Done |
|---|---|---|
| 24 (and 10): the interior in shade by day | "Light by sky only" | The opening is lit by the sky only |
| 25: the cathedral's outside | "Fix facades first" | Places of worship have church facades, in code |
| 26: quote q0013 | "Drop q0013, requote later" | Released in the ledger, unspent; no new quote |
| 23: K7 at fixed views | The owner merged PR #10 after seeing its screenshots | Closed |

**Rebuilt** for the test area (`python -m v2.build test g3`): **57 of 57 stages, 273 gate entries, 0 fail** (248
before; the 25 new ones are F16 to F19, L5.7 and K3v-sky). No threshold was changed. Release `cc4d856c63d4`.

### 10.1 The opening is lit by the sky only

**The rule.** For the pixels inside a cutaway's opening (the cut and the inside faces): the hour's sky light at one
level, the same on every face. No cast shadow, from the building's own kept shell or from anything else. No sun,
no golden-hour fill and no moon by the face's direction. The hour's colour stays, and the night takes its share of
colour out as everywhere. Spec: `v2/docs/specs/landmark-cutaways.md` rule 3 and "In the viewer".

**Where.** In the viewer's light pass (`LIGHT_CUT_FS`, `v2/web/src/gl/shaders.ts`), which is used only while a
cutaway is on. The opening is told by the cutaway tiles' own `k`. No tile changed for it: nothing is baked.

**The numbers chosen** (`v2/config/light.json` "cutaway"). The light is the sky light (`sun.ambient` 0.58 times
the hour's sky colour) times a level:

| Hour | Sky light | Level | Light on the opening | Why |
|---|---|---|---|---|
| Day | 0.58, white | **1.47** | **0.85** | The kept outside stone's median at 13:00 was 0.85 (section 9). The plain sky light, 0.58, is still the shade's level |
| Golden hour | 0.78, warm | 1.08 | 0.84 | The outside stone's level at 21:18 |
| Night | 0.25, deep blue | 1.22 | 0.31 | The outside stone's level at 23:15 |

Between them the level moves with the sky's colour, without a step (unit test).

**Measured** (gate `check_cutaways_view`, 24 June, 1:1, with the look pass and the night lights off so that a pixel
is its colour times its light; lit level is lit over unlit luminance, pale surfaces, median):

| Cathedral | Interior, before | Interior, now | Kept outside stone |
|---|---|---|---|
| Day, 13:00 | 0.494 | **0.853** | 0.835 |
| Golden hour, 21:18 | 0.824 | **0.845** | 0.843 |
| Night, 23:15 | 0.304 | **0.306** | 0.270 |

- The palace's and the abbey's placeholder interiors measure the same (0.854, 0.844, 0.305 and 0.854, 0.843,
  0.309) beside outside levels of 0.89 / 0.86 / 0.29 and 0.90 / 0.86 / 0.29.
- At the cathedral view at 2:1 the interior's level by day lies between 0.851 and 0.854 for 90% of its pale
  pixels: one light. The outside stone in that tighter view measures 0.755 by day (more of it is turned from the
  sun), 0.843 at golden hour, 0.261 at night.
- The outside level differs from section 9's 0.85 / 0.84 / 0.31 because these frames have no window glow and no
  look pass, and frame another part of the building.

| Gate | What | Result |
|---|---|---|
| K3v-sky-even, 3 landmarks x 3 hours | Opening pixels that are not their unlit colour times the one sky light, by more than 1 of 255 | **0** of 31,208, 32,416 and 43,691 |
| K3v-sky-outside, 3 x 3 | Pixels the rule changes outside the opening (the same frame with `?off=cutlight`) | **0** in all 9 |
| K6v-off, 7 views | A view after the cutaway was on and off against one that never had it on | 0 |
| By hand, cathedral view at 2:1, day, golden hour, night, with and without the look pass | Pixels the rule changes outside the opening | **0** in all 6; it changes 112,671 to 124,832 inside |

Sheets: `v2/docs/img/test_cutaway_cathedral_skylight.jpg` (before and after at day, golden hour, night) and
`test_cutaway_cathedral_skylight_wide.jpg` (in the map at 1:2, and the cutaway off).

### 10.2 Church facades

**Which buildings**, from the data (`v2/data/scene/worship.py`; spec `v2/docs/specs/facades.md` rules 14 to 20):
OSM outlines tagged `building=church`, `cathedral` or `chapel`, or `amenity=place_of_worship` (a new fetch,
`fetch_osm_worship`, 52 elements over the commune); the landmark list's cards of category "church"; an entry in
`landmark_styles.json` with `"kind": "place_of_worship"`. Ten in the test area:

| Building | Source | Share of the ACT building | Church windows | House windows replaced |
|---|---|---|---|---|
| Notre-Dame Cathedral | `landmark_styles.json` (OSM maps it as a point only) | all | 65 | 259 |
| Sainte-Cunégonde, Clausen | OSM way 48994118 | 97% | 24 | 84 |
| Saint-Alphonse | OSM way 48995724 | 94% | 30 | 155 |
| Saint-Mathieu, Pfaffenthal | OSM way 51071557 | 91% | 15 | 61 |
| A church beside St Michael's, no name | OSM relation 11371126, `building=church` | 90% | 41 | 175 |
| Al Kapell, Rham plateau | OSM way 48994393, `building=chapel` | 97% | 14 | 64 |
| St Michael's | OSM way 48994777 | 69% | 9 | 40 |
| Trinity Church | OSM way 52469831 | 38% | 19 | 158 |
| St Jean du Grund (the abbey's church) | OSM way 32858724 | 14% of the abbey's building | 23 | 73 |
| The hospice's church, Pfaffenthal | OSM way 162041608 | 8% | 9 | 58 |

- 873 walls are church walls. 1,127 house windows and 20 shop fronts went; 249 church windows came.
- Where the church is part of a larger ACT building (the last four), only the walls in the OSM outline changed.
- Not taken: OSM nodes (prayer rooms in houses are mapped so) and one site relation (the abbey's cultural centre,
  tagged `amenity=place_of_worship`: a list of buildings, not an outline).
- The Saint-Quirin chapel has no ACT building.

**What they get.**
- **Windows:** one row of tall arched windows per wall, 1.3 m wide, from 2.6 m above the wall's bottom to 1 m
  under the eave, 9 m at most; one per bay of 4.5 m, and between buttresses one per gap. Round-headed; pointed on
  the cathedral (its entry in `landmark_styles.json`). Leaded dark glass with some stained panes, a stone frame.
  No shutters.
- **Walls:** stone (the kind "place_of_worship" in `landmark_styles.json`); the abbey's church keeps the abbey's
  white, its own entry. No floor cornices, no banded ground floor.
- **Doors:** planks under a round arch, no fanlight. No shop fronts.
- **Night:** a church is lit or dark as a whole. Lit, its windows show a dim stained-glass glow (0.42 of a house
  window's strength, no halo). On the three churches that are a church all over, the light the night pass adds
  went from a mean (87, 70, 43) of 255, warm, over 37,983 pixels to (54, 46, 42) over 9,392.
- ACT gives many church walls as triangles, which hold no tall window. A church's walls in one plane are joined
  first (489 joined walls).

**Gates.** F16 to F19 on the layout, L5.7 on the drawn tiles: 0 shutter pixels, 0 shop front pixels and 0 window
glass pixels in a house window's colour on the buildings that are a church all over (3 buildings, 258,160 pixels,
10,607 of them church glass). F3 (straight rows) holds on church walls: one sill line, one top line.

**Every other pixel is as it was.** Measured against the build before (`f39c120ae255`):

| What | Result |
|---|---|
| Tile files of ground, relief, water, transport, structures and trees, all zooms | all identical, byte for byte |
| Layer 5 tile files without a church pixel | 228 of 228 identical |
| Layer 5 tile files that differ | 50, every one holds a church |
| Viewer, cutaway off, day and golden hour: 16 frames at 1:2 to 2:1 (the churches, Grund, the Bock, the facade view, tunnel view) | 3,874 to 176,832 pixels differ per frame; **all on church buildings**, 0 elsewhere |
| The same by night: 13 frames | all on church buildings but for 0 to 701 pixels per frame within 3 m of one (the halos of the house windows that are gone); 0 further away |
| Night window list (`windows.bin`) | 19,318 of 19,727 rows unchanged at the same place; the 409 changed rows are all on a building with a church part; 97 church windows added at the end |
| Far zoom (the whole area, merged tiles) | 263,172 pixels differ by day; 12,222 on a church, the rest by 19 of 255 at most |

- The far zoom's merged tiles are lossy: 16 of them hold a church and were coded again, so their other pixels
  moved by a few levels. The 17 merged tiles without a church are identical.
- To keep it so, each church wall remembers how many openings the house rule had given it. A window's glass tone
  and a night window's seed go by the opening's place in the order of all openings; without the count every
  later window in the map would have changed tone and every later night window its chance to be lit.

Sheets: `v2/docs/img/test_church_facades.jpg` (the cathedral, St Michael's, St Jean du Grund; day and night, before
and after) and `test_church_facades_others.jpg` (the other five that the camera sees well).

### 10.3 q0013 is dropped

- Released in the ledger on 13 November, unspent and never approved. No replacement quote was made. A fresh quote
  for the palace and the abbey comes only after the church facades and the light rule are settled.
- **One change to the ledger's rule, needed for it.** `release` took only approved quotes; q0013 was never
  approved, and the command refused. It now also takes an unapproved quote: the quote can then no longer be
  approved or run. It cannot make a spend possible. Unit test and `v2/docs/specs/ledger.md` updated.
- Ledger: valid. Phase 3 line: $8 cap, $0.8928 spent, $0 committed, $7.1072 left.

### 10.4 Gates, with the numbers near their limits

| Check | Before | Now | Limit |
|---|---|---|---|
| Build stages | 56 of 56 | **57 of 57** (the new fetch) | all |
| Gate entries, failing | 248, 0 | **273, 0** | 0 |
| Line score, building edges | 96.33% | **96.35%** | ≥ 95% |
| Line score, window rows | 99.84% | 99.84% | ≥ 95% |
| Shadows at 10:00, 13:00, 16:00 | 98.6%, 99.63%, 97.18% | the same | ≥ 97% |
| Seams, ground / water / transport | 2.645 / 1.502 / 1.395 | the same | ≤ 3 |
| No baked shadows, worst material | 4.0% | 4.0% | ≤ 5% |
| K1a cathedral cut outline; K3 wall tone | 97.2%; 2.0% | the same | ≥ 95%; ≤ 5% |
| First view; panning | 0.096 s; 90.6 fps | 0.092 s; 92.2 fps | ≤ 0.5 s; ≥ 60 |

- The first build of this change failed the no-baked-shadows gate on one material: the glass of Saint-Alphonse,
  0.48 in shade against lit. The cause was the drawing, not light: stained panes were lighter and darker than
  plain ones, and a wall's few panes gave another median than the next wall's. Every pane is now as light as the
  plain glass and differs in colour only. The limit was not touched.
- The window-row score samples the sill of an arched window, not its top: an arch has no straight top.

### 10.5 What still looks wrong

- **The church windows are a rule, not the buildings' own.** Every wall gets the same tall window. The cathedral
  has no rose window, no tracery, no portals; its towers have one slit a side and no belfry openings. Low walls
  get small arched windows that read as oddly small beside the tall ones.
- **Stained glass by day is muted.** Every pane has the plain glass's brightness, to keep the shadow gate honest,
  so amber reads as brown. Inside the cutaway the painted glass is far brighter than the outside's.
- **Blank church walls.** Saint-Alphonse's upper nave wall and some of St Michael's walls are flagged as party
  walls and get nothing. St Michael's own walls show few church windows to the camera.
- **St Jean du Grund's nave windows do not glow at night.** That wall's outward direction is taken from the
  centre of the whole abbey building, which lies on the other side, so the night list leaves it out. The same
  was true of its house windows.
- **The unnamed church beside St Michael's** (OSM relation 11371126, noted there as "transformation into
  flats?") was a pink house and is now a stone church with tall windows. It is what the data says; it may be wrong.
- **Mixed buildings.** Trinity Church and the hospice's church are stone only on their church walls; the join
  with the rest of the building is abrupt.
- **Night:** at 23:15 about half the churches are dark by chance; the glow is in square panes and reads as
  coloured tiles at 2:1.
- **The interior's light is flat.** By day it is as bright as sunlit stone on every face, so the opening has no
  depth beyond the painting's own lines; at golden hour it is strongly yellow.
- From section 9, unchanged: the pews are too big, the red door, trees over the lower right, the soft painting.

### 10.6 Not verified

- On a phone or with a real GPU window (headless Chrome on this laptop only).
- With the simulation running (frames were taken with `nosim`).
- Other seasons and snow on the lit opening and on the church facades.
- The church rule outside the test area: the commune was not built.
- Whether each tagged building is a church in fact (no photographs were consulted).

### 10.7 Open questions

23 to 26 are closed (above). New:

27. **The unnamed church beside St Michael's** (OSM relation 11371126): keep it as a church, or enter it in a
    small exceptions list as a house? (Answered on 13 November: "Back to a house", section 11.)
28. **St Jean du Grund** keeps the abbey's white. Stone, as the other churches, or white?
29. **Stained glass by day:** muted so that the shadow gate holds. Accept, or give church glass its own measure
    in that gate so the panes can be bright?
30. **Night:** a church is lit as often as a home's window (55% in the evening, 18% late). Always lit, always
    dark, or as it is?
31. **The night level of the opening** (0.31, the outside's level) leaves the nave a dim blue room. Brighter at
    night, as if lit from inside?
32. **Window numbering.** Glass tones and night seeds go by an opening's place in the order of all openings,
    which is why church walls must remember the house rule's count. At Phase 4 the whole city is built anew: key
    them by building and wall then, and drop the count? Every window's tone would change once.
33. **Other landmarks' facades** (the palace and the rest of the landmark list) are not covered by this rule and
    were not touched. Which next, if any?
34. **A fresh quote for the palace and the abbey:** say when.


## 11. Church outsides, round two; the building beside St Michael's is a house (13 November, $0)

Branch `v2-phase3-churches`, into `v2`. **Spent: $0.** No pod, no quote made, none approved.

The owner decided two things on 13 November 2026 and accepted a third. Each is done as decided and nothing wider.

| Question | The owner's words | Done |
|---|---|---|
| 27: the church beside St Michael's | "Back to a house" | Entered in an exceptions list; it keeps the house rule |
| The church facades look correct but plain | "One more round" | One more round of code art on church outsides, by rule |
| The ledger's `release` takes an unapproved quote (section 10.3) | "Keep it" | Recorded; nothing to change |

**Rebuilt** for the test area (`python -m v2.build test g3`): **57 of 57 stages, 278 gate entries, 0 fail**
(273 before; the new ones are F21 to F24 and L5.8). No threshold was changed. Release `7c39be2ef469`.

### 11.1 The building beside St Michael's

- OSM relation 11371126 is tagged `building=church`, with the note "transformation into flats?". It had become
  a stone church with 41 tall windows.
- **The exceptions list:** `v2/data/structures/worship_exceptions.json`. One entry per OSM outline that is tagged
  as a place of worship and is not to be drawn as one: its id, the reason, the date, the owner's words. An
  outline listed there makes no building a church (`worship.py`). One entry so far.
- **Measured against the build before church facades** (`f39c120ae255`):

| What | Result |
|---|---|
| Layer 5 tiles that hold the building | 4 |
| Of them identical to that build, byte for byte | 2 |
| The other 2 | They also hold St Michael's, which is a church now |
| The building's own pixels in all 4 tiles | 99,669; **14 differ** |
| Where the 14 are | One patch of 5 by 8 pixels in tile `122_64`, each within 2 pixels of a St Michael's pixel |
| Its night windows | 51 rows, identical to that build's, at the same row numbers |

- The 14 pixels: a house window that the house rule had put on a St Michael's wall stood proud of this
  building's wall there. St Michael's has no house windows now, so 7 pixels show this building's wall again, and
  7 beside them lost that window's ink line.
- In the map it is a cream stone house with blue shutters, as it was in that build.

### 11.2 Church outsides: what the rule does now

Code: `v2/data/scene/church.py` (new: the layout), `facades.py`, `worship.py`, `v2/layers/art_a.py` (the
drawing), `v2/layers/data.py` and `v2/web/src/gl/shaders.ts` (night). Spec: `v2/docs/specs/facades.md` rules 21
to 30, `layer-05-buildings.md`, `layer-10-night.md` rule 5. Everything follows from the walls' outlines, their
heights and the church's footprint. Nothing is placed by hand.

- **Windows sized to the wall.** A tall window is 0.26 of its own height wide (1.0 to 2.6 m; it was 1.3 m
  everywhere) and up to 12 m tall (9 m before). From 1.5 m wide and 4.5 m tall it has **tracery**: a stone
  mullion, two lights with their own heads, a round top light. Narrower, it is a lancet.
- **Low walls.** The sill drops with the wall (0.3 of its height, 1.2 to 2.6 m). A wall too low for a window
  2.6 m tall gets **round windows** (1.1 m) if it is 3.4 m high or more, and nothing if it is lower. No small
  arches.
- **Buttresses** between the bays of a row of three windows or more, on walls 6 m high or more that are not a
  tower's, where the strip lies in the wall's outline. Where ACT models the buttresses itself (Sainte-Cunégonde,
  the cathedral's nave), none is added. A **string course** under the sills and a **corbel table** under the
  eave on every wall high enough, so tall walls without windows are not blank.
- **The entrance front**, one per church, is told from the data in this order:
  1. the wall that holds an OSM door tagged `entrance=main`;
  2. the end of the footprint's long axis where a tower stands (if only one end has one);
  3. the end opposite the apse, which is the end where the footprint narrows;
  4. the end with a wall onto a street;
  5. the largest wall that holds any door.
  At an end it is the outermost wall that faces out along the axis and can hold the portal.
- **The portal** is an arched doorway with two orders of stone, a tympanum and two plank leaves, on the ground
  in the middle of that front (or where the OSM door is). **A rose** stands over it where a circle of 2.2 m or
  more fits the wall; up to 5 m.
- **Belfry openings**, louvred, near the top of tower walls: one, or a pair on a wall 5 m long or more. A wall is
  a tower's when its top stands 8 m or more over the church's main eave and it is slender or stands on the roofs.
  No clock.
- **Free-standing walls.** A church wall is free where no other building's wall stands against it. What a
  neighbour's wall covers is cut out of its outline; the rest gets windows. Before, a wall with any neighbour
  along half the shorter wall's length was a party wall all over. 22 church walls were freed so.
- **The outward side** of a church wall is the side outside the building's footprint; where that does not tell,
  it points away from the centre of the church part, not of the whole building. 88 church walls were turned
  round, St Jean du Grund's nave wall among them.
- **A church that is most of its building is the church all over.** St Michael's OSM outline leaves out its
  tower, which kept house windows. Where the outline covers half the building's footprint or more, every wall is
  now the church's. This is wider than "walls wrongly treated as party walls"; it is listed as question 35.
- **Night.** A lit church shows the day's panes in the four stained colours, each lifted by the warm light behind
  it, with dark lead lines; the frame, mullion, tracery and spokes stay dark. Strength 0.8 of a house window's
  (0.42 before), no halo. Still lit or dark per church as a whole. Belfry openings and doors stay dark.
- **Stained glass by day.** Seven panes in ten are stained (four in ten before), at 85% of the palette's colour
  (50% before), and every pane is scaled to the plain glass's brightness. So the colour is richer and the
  brightness is one. The no-baked-shadows gate and its 5% limit were not touched; its worst material is
  4.0% (4.0% before).

**What each church got** (from `facades.json`; gate F25 reports it):

| Church | Entrance front, told by | Portal (w x h, m) | Rose | Tall windows: traceried / lancet | Round | Belfry openings (tower walls) | Buttresses | Party walls freed | Walls turned | Church windows before |
|---|---|---|---|---|---|---|---|---|---|---|
| Notre-Dame Cathedral | the OSM main entrance | 3.0 x 5.4 | 4.3 m | 42 / 20 | 2 | 14 (7) | 4 | 2 | 29 | 65 |
| Sainte-Cunégonde | the tower end | 1.7 x 3.0 | 2.4 m | 10 / 11 | 2 | 8 (4) | 0 | 0 | 15 | 24 |
| Saint-Mathieu | the tower end | 1.6 x 2.9 | 2.3 m | 7 / 9 | 5 | 8 (4) | 4 | 3 | 1 | 15 |
| Saint-Alphonse | the end onto a street | 2.8 x 5.1 | 5.0 m | 2 / 50 | 2 | 0 (0) | 17 | 9 | 8 | 30 |
| Hospice church | opposite the apse | 1.6 x 2.9 | none fits | 6 / 1 | 1 | 0 (0) | 5 | 0 | 2 | 9 |
| St Michael's | the tower end | 1.8 x 3.2 | none fits | 5 / 15 | 2 | 6 (4) | 8 | 8 | 2 | 9 |
| Al Kapell | the end onto a street | 2.2 x 4.0 | 2.2 m | 2 / 12 | 0 | 0 (0) | 0 | 0 | 4 | 14 |
| St Jean du Grund | the OSM main entrance | 3.4 x 6.1 | 5.0 m | 0 / 22 | 0 | 6 (4) | 1 | 0 | 16 | 23 |
| Trinity Church | the OSM main entrance | 3.4 x 6.1 | 5.0 m | 12 / 2 | 0 | 0 (0) | 12 | 0 | 11 | 19 |

- 780 walls are church walls (873 before, which counted the building that is a house again); 291 church windows
  (249 before); 1,006 house windows and 12 shop fronts replaced.
- Of the nine, three have an OSM main entrance (the cathedral, St Jean du Grund, Trinity Church). For the other
  six the front is a guess from the geometry.

### 11.3 Gates, with the numbers near their limits

| Check | Before | Now | Limit |
|---|---|---|---|
| Build stages | 57 of 57 | 57 of 57 | all |
| Gate entries, failing | 273, 0 | **278, 0** | 0 |
| Line score, building edges | 96.35% | 96.35% | ≥ 95% |
| Line score, window rows | 99.84% | 99.84% | ≥ 95% |
| Line score, church tracery (new) | - | 99.68% | ≥ 95% |
| Shadows at 10:00, 13:00, 16:00 | 98.6%, 99.63%, 97.18% | the same | ≥ 97% |
| Seams, ground / water / transport | 2.645 / 1.502 / 1.395 | the same | ≤ 3 |
| No baked shadows, worst material | 4.0% | 4.0% | ≤ 5% |
| OSM entrances placed as doors | 93.59% | 93.59% | ≥ 90% |
| K1a cathedral cut outline; K3 wall tone | 97.2%; 2.0% | the same | ≥ 95%; ≤ 5% |
| K6 (cutaway off) and K3v-sky (sky light), every entry | 0 | 0 | 0 |
| First view; panning | 0.092 s; 92.2 fps | 0.097 s; 91.7 fps | ≤ 0.5 s; ≥ 60 |

- **Panning depends on what else the laptop is doing.** The build before this last one measured 67.1 fps while
  other projects' tests ran on the laptop (load average 6 to 23 on 12 cores). Measured then by hand, back to
  back: the old release 77.6 fps, the new one 66.1. The final build, on a quieter machine, measured 91.7. The
  change adds nothing to a daytime frame; the night pass has 27 more window rows of 19,851.
- **Three builds were needed.** The first moved the night windows' row numbers: a church wall that was turned
  round no longer gave the dark rows that keep every other window's number, so 9,588 rows changed and other
  buildings' windows would have been lit differently. Fixed at the cause (`night_data` keeps those rows by the
  house rule's own frame; unit test). The second counted four OSM entrances as not placed, because the
  portal had replaced their doors (93.24%). The portal now keeps the door's source.
- The no-baked-shadows gate was kept honest by drawing, not by its limit: a buttress is the wall's own stone with
  dark outlines, not a strip of paler trim, because a wide strip of another stone inside the trim's material
  would move that material's median on one side of a church.

New and changed gates. None loosens a limit.

| Gate | What | Result |
|---|---|---|
| F3 (changed) | On a church wall, the windows of one kind have one sill line and one top line (it was one row per wall; a tower now has a row and belfry openings) | 0 walls off |
| F16 (changed) | Every church window is the rule's: its kind's width for its height and wall (it was "1.3 m wide") | 0 |
| F17 (changed) | None lower than its kind's least height (2.6 m for a tall window; it was 2.2 m), none into the eave | 0 |
| F21 (new) | One entrance front per church; a rose only over the portal, on its axis | 0 off; 9 of 9 have one portal |
| F22 (new) | Belfry openings only on tower walls, and above the main eave | 0 |
| F23 (new) | Buttresses upright, one width, one top line per wall, inside the outline, clear of openings, none on a tower | 0 |
| F24 (new) | No church wall's normal points into the footprint | 0 |
| L5.8 (new) | Tracery is straight: the mullions of traceried windows, scored as the line score is, same 95% limit | 99.68% of 931 seen samples |
| L5.7 | Now 6 churches are a church all over (3 before): shutter, shop front and house-glass pixels on them | 0, 0, 0 |

### 11.4 Every other pixel is as it was

Measured against the build before (`cc4d856c63d4`):

| What | Result |
|---|---|
| Tile files of ground, relief, water, transport, structures and trees, all zooms (5,658 files) | all identical, byte for byte |
| Layer 5 tiles at 1:1 | 168 identical; **21 differ, every one holds a church** |
| Differing layer 5 pixels | 125,866 on a church building (or the building that is a house again); **0 elsewhere** |
| Layer 8 (buffers) files | 1,196 identical, 152 differ (the tiles with a church: ids and depth of the openings) |
| Far zoom (merged, lossy) files | 71 identical, 34 differ (the merged tiles that hold a church were coded again) |
| Viewer, cutaway off, 14 frames by day (the nine churches and the house at 2:1, the cathedral at 3:2; Grund 1:2, the Bock 3:4, the abbey 1:1, the facade view 2:1) | 1,668 to 105,280 pixels differ per frame; **all on those buildings** but 162 pixels in 3 frames within 3 m of one; **0 further away** |
| The same by night, 14 frames | 1,666 to 145,811 differ per frame; all on those buildings but 5,917 within 3 m (the halos of house windows that came or went); **0 further away** |
| Night window list (`windows.bin`) | 19,651 of 19,824 rows unchanged at the same place; the 173 changed rows are all on those buildings; 124 church windows at the end (97 before) |

- "Those buildings": the nine churches and the building beside St Michael's.
- The 162 daytime pixels within 3 m are in the three frames that are not at a whole zoom step (3:2, 1:2, 3:4),
  at the buildings' edges, where a frame pixel straddles two map pixels.
- A frame pixel is told to be on a church from layer 8 (the nearest surface there is a church building's, in the
  old or the new build).
- Church windows facing the camera, by night rows: the cathedral 35 (34), Sainte-Cunégonde 11 (12), Saint-Mathieu
  10 (5), Saint-Alphonse 25 (9), the hospice's church 6 (9), St Michael's 10 (0), Al Kapell 8 (7), St Jean du
  Grund 11 (4), Trinity Church 8 (3). Belfry openings have no glass and no row.

Sheets (before and after, 13:00 and 23:15 on 24 June, 1600 by 1000, `nosim`):
`v2/docs/img/test_church_facades_round2.jpg` (the cathedral, St Michael's, St Jean du Grund, Sainte-Cunégonde,
Saint-Alphonse), `test_church_facades_round2_others.jpg` (Saint-Mathieu, Trinity Church, the hospice's church, Al
Kapell, the building that is a house again) and `test_church_facades_round2_cutaway.jpg` (the cathedral cutaway
by day; the abbey with St Jean).

### 11.5 What still looks wrong, church by church

Looked at in the frames of the sheets below (24 June, 13:00 and 23:15, 2:1; the cathedral at 3:2).

- **Notre-Dame Cathedral.** The portal and the rose are on the front that holds the OSM main entrance. It faces
  west, away from the camera. The seen sides have traceried windows between ACT's buttresses and
  belfry pairs on the three towers. The big tower's lower faces are still tall blank stone with one small round
  window. The low rooms round the choir have small lancets. No flying buttresses, no gables over the windows.
- **St Michael's.** Mostly hidden behind its neighbours' roofs. The tower now has belfry openings and a lancet
  and no house windows; its octagonal top is plain. The part of its ACT building outside the OSM outline is a
  church now too (question 35); whether that part is church was not checked. The portal is on a low wall at the
  tower end that faces south-west, away from the camera.
- **St Jean du Grund.** Still white. Its nave wall is free only 4.6 m above the cloister roof, so the windows
  are narrow lancets without tracery. The portal and the 5 m rose are on the south-west front, away from the camera.
  The nave windows now face the camera (11 night rows against 4), but at 23:15 this church is dark by chance, so
  the frame does not show the glow.
- **Sainte-Cunégonde.** Reads best. The rose on the tower is small (2.4 m), and the portal under it (1.7 m) is
  hard to see. A plain side door stays on the nave.
- **Saint-Alphonse.** The upper nave wall has its windows. Buttresses appear on part of it only: further along,
  the strip would cross the aisle roof's line and is left out, so the rhythm breaks. The round apse is still
  blank above the course: its facets are under 2.2 m. The stair turret has lancets and no belfry openings (it
  rises 3.5 m over the main eave, a tower needs 8 m).
- **Saint-Mathieu.** Largely behind trees and houses. Its round apse is blank but for the course and the corbels.
- **Trinity Church.** The courtyard wall has traceried windows and buttresses. Only the church walls are stone,
  so the join with the rest of the building is abrupt. Portal and rose are on the north-east front, away from the camera.
- **The hospice's church.** Wide traceried windows and buttresses on a brick building: the join is abrupt. No
  rose fits its front (3.3 m wide).
- **Al Kapell.** Behind trees in every frame. Its portal (2.2 by 4.0 m) is large for a chapel 8 m high.
- **All of them.** Buttresses are flat strips with dark edges: no depth, no shadow. One tracery, one rose and one
  portal pattern everywhere. At 1:1 a rose is a coloured disc with a few spokes; it reads as a wheel only at 2:1.
  Stained glass by day is richer in colour but stays as dark as plain glass. At 23:15 about half the churches are
  dark by chance (question 30). The portals face away from the camera on five of the nine.
- From section 10.5, unchanged: mixed buildings, the flat light inside the cutaway, the painted interior's flaws.

### 11.6 Not verified

- On a phone or with a real GPU window (headless Chrome on this laptop only).
- With the simulation running (frames were taken with `nosim`).
- Other seasons, snow and golden hour on the new church detail (frames are 24 June, 13:00 and 23:15).
- The rule outside the test area: the commune was not built. Nine churches are a small sample for a rule.
- Whether each entrance front is the real one. No photographs were consulted.
- Whether the rest of St Michael's ACT building (the part outside the OSM outline) is all church.

### 11.7 Open questions

27 is closed (above). 28 to 34 stay open; 29 is half answered: the glass is richer by day within the gate.
New:

35. **A church that is most of its building is now the church all over** (St Michael's tower lies outside its
    OSM outline and had house windows). Keep that, or go back to the mapped outline and list towers apart?
36. **The entrance front is a guess for six of nine churches.** Enter the true front per church in a small data
    file, as for the landmark materials, or leave the rule?
37. **Buttresses are drawn, not built:** they cast no shadow and have no depth. Enough, or model them as geometry
    in Phase 4 (that changes roofs and shadows near churches)?
38. **The outward side** is now right for church walls only. The same mistake stands on other large buildings
    (their night windows on such walls do not glow). Apply the footprint rule to every building at Phase 4? Every
    such wall's windows would move once.
39. **One pattern for every church:** the same tracery, rose and portal everywhere, round heads everywhere but
    the cathedral. Give more churches their own entry (pointed heads, a bigger rose), or leave it?

## 12. The paint trial is prepared: detail transfer, and what v1's own art gives for free (21 November, $0)

Branch `v2-phase3-detail`. **The preparation spent $0** and started no pod. One quote was recorded, q0016; the
owner approved it on 21 November after seeing this section's results ("Approve q0016"). Its run is section 13.

The owner asked whether v2 can reach v1's art style, and on 13 November chose "Prepare it, then quote" for a
small paint trial. This section is the preparation. Question 35 is closed: "Keep it" (decisions log).

### 12.1 What was found first

- **Why the bake-off's paintings were plain.** v1's style model was trained on v1's capture: ACT's
  photo-textured buildings on the aerial photo, with a line guide. The bake-off gave it the flat code render
  instead, and it handed that back nearly unchanged (C1p, C4). Its input was the difference, not the model.
- **v1's captures and paintings lie on v2's map.** v2 kept v1's camera at twice the scale. Measured on the
  cathedral block: the code art and v1's capture agree to the pixel (shift 0, 0).
- **v1's paintings do not lie on their own capture.** They drift from it by a median of 10 to 26 v2 pixels
  (1.3 to 3.3 m) per block, and by up to 67 for single buildings. That is v1's wavy look, measured.
- **v1's art is coarser than v2's map.** v1 was painted at 0.293 m per pixel; v2's map pixel is 0.125 m.

### 12.2 Detail transfer (`v2/bakeoff/detail.py`)

A painting is never shown as it is. Building by building it gives two things to the code art:

- **Colour:** one colour for the building's walls and one for its roofs, read from the painting (walls from
  the lit side, so a painted shadow does not darken it).
- **Texture:** the painting's fine brightness changes inside each face, clipped, fading to nothing at the
  code art's own edges.

Everything else stays the code's: shape, ink lines, windows, doors, shutters, trim, ground, roads, rails,
water, trees, light and shadow. Each building's painting is first shifted to where its edges meet the code
art's; a building whose own shift is unsure takes its neighbours'.

### 12.3 The free version: v1's finished art as the painting

`python -m v2.bakeoff detail` on six blocks of 256 m (cathedral, palace, Grund and the abbey, the Bock,
Pfaffenthal, Clausen), each also at its central 128 m. Numbers: `<data>/v2/test/bakeoff/detail/checks/free.json`.

| | Result |
|---|---|
| Painted light across one building's walls (spread of its faces' brightness, median per block) | v1's art: 29% to 66%. After the transfer: 0.6% to 2.0%. The code art: 0.3% to 1.6%. |
| Code ink pixels changed | 0 in every block |
| Building parts given a colour (both scales counted) | 1,687 of 1,906 (219 hidden by a painted tree or all edge) |
| Buildings placed by their own shift / by their neighbours' | 454 / 619 of 1,073 |

Sheets (code art, transfer, the painting; the first two under a plain preview sun, not the viewer's light):
`v2/docs/img/test_detail_v1art_blocks.jpg`, `test_detail_v1art_close_1.jpg`, `test_detail_v1art_close_2.jpg`.

**How it looks, plainly.** It is not better than the code art.

- Roof and wall colours follow v1's palette: slate roofs, sand walls. That is truer to the aerial photo than
  the code's rule (which gave red tiles to roofs that are slate), and it is also greyer and less varied.
- The texture is smeared up close. v1's art is 2.3 times coarser than the map and more than half the buildings
  could not be placed by their own edges.
- It does not read as v1. v1's look is mostly its ink weight, its lit and shaded sides, its trees and rock:
  the things this method leaves to the code on purpose.

So the free version shows the method works mechanically (even light, lines untouched) and that v1's finished
art is too coarse and too loose to be the source.

### 12.4 The paid trial, quoted: T1

The same six blocks painted again by v1's style model from what it was trained on, v1's capture, with v2's
own line layout as the guide. Two scales, two candidates each: 24 paintings.

- **p250:** 0.25 m per model pixel, v1's scale, one painting per block.
- **p125:** 0.125 m, v2's scale, the block's central 128 m. The capture is enlarged two times for it, which
  the model has not seen in training.

| Quote | GPU | Expected | Worst case | Phase 3 after it, worst case |
|---|---|---|---|---|
| q0016 | RunPod A100 SXM, secure, $2.19/h (read 21 Nov) | $0.74 (20 min) | $1.09 (30 min cap) | $6.02 of $8 left |

Inputs are made (`python -m v2.bakeoff inputs detail`), the job is `T1` in `jobs.py`, and
`python -m v2.bakeoff detail --source T1` runs the transfer and the sheets on what comes back.

**What it can and cannot show.** It shows whether fresh paintings at v2's scale follow v2's lines closely
enough to give sharp texture, and how straight the model paints when its guide is exact. It will not by
itself make v2 look like v1: for that the paintings would have to be used more directly, which brings back
the questions of baked light and line straightness. The 24 paintings are the evidence for that choice too.

### 12.5 How long the build takes (for the question of a server)

From the stage manifests of the last full build of the test area (two workers, this laptop): **66 minutes of
stage time, 59 stages**. About two thirds is checks (the five longest: layer checks 7.9 min, seams 7.7, no
cars 7.2, independence 4.7, vehicles 3.9); the layers themselves are about 16 minutes. The commune is about
33 times the test area. At the same rate that is about 36 hours here, most of it work that splits by tile, so
a machine with many cores would cut it to a few hours. That is an estimate from area, not a measurement.

### 12.6 Not verified

- The full build and its gates were not run for this branch: it adds a tool and a job and changes no layer,
  check or threshold. The tool's tests and the ledger's pass (46 of 46). CI has not run.
- The transfer has only been seen on sheets, not in the viewer under its own light, and not at night.
- Nothing was tried on tiles: this is a trial on windows, not a layer.
- The aerial photo's licence for use as a painting input beyond v1's is not checked.

### 12.7 Open questions

40. ~~Approve q0016 (T1, expected $0.74, worst case $1.09)?~~ Approved on 21 November.
41. **If the fresh paintings are sharp but the result still does not read as v1:** try them used more
    directly (their own lines and tone, with light removed by rule), or stop the paint route and spend the
    effort on the code art's ink, trees and rock?
42. **Roof and wall colours from the photo.** The code's rule gives red tiles where the photo shows slate.
    Should building colours follow the aerial photo (through a painting or straight from the capture),
    whatever happens to the texture?

## 13. The paint trial ran: T1 (21 November, $0.71)

Branch `v2-phase3-detail`. The owner approved q0016 on 21 November ("Approve q0016").

| | |
|---|---|
| Spent | **$0.7078** (quote: expected $0.74, worst case $1.09). Pod `sk3bylykkbwscf`, A100 SXM, secure cloud, $2.19/h, 19.2 minutes, finished, terminated. |
| Made | 24 of 24 paintings, 20.9 s each; model load 269 s |
| Phase 3 | $1.6006 of $8 spent, $6.3994 left, nothing committed |
| Reconciled | By account balance: RunPod's fell by $5.3124 since before the first v2 pod, the ledger has $5.3166. The per-pod billing lines could not be read today. |
| Pods | None of ours left (`python -m v2.bakeoff pods`); `luxembourgish-asr-pilot` not touched |

### 13.1 The paintings themselves

Given what it was trained on (v1's capture and a line guide), v1's style model paints v1's look, and at v2's
scale it is sharp. That is the trial's main result, and it changes what Phase 2 found: the bake-off's paintings
were plain because of their input, not because of the model.

- **Placement.** v1's capture lies on v2's code art to the pixel in all six blocks. Each new painting sits
  0 to 2 px across and 0 to 12 px down from its capture (up to 1.5 m), nearly the same over a whole window.
- **Lines** (gate #6: the model's building edges and window rows found within 1 px; limit 95%), the six
  p125 windows pooled, 141,412 edge samples and 10,831 window samples:

| | Building edges | Window rows |
|---|---|---|
| Code art | 95.8% | 99.9% |
| Paintings as painted (two candidates) | 87.9%, 86.2% | 89.1%, 87.7% |
| Paintings after per-building placement | 92.0%, 91.0% | 86.0%, 85.3% |

  The paintings put most windows where v2's layout has them, and still miss the gate by 3 to 10 points.
- **Light.** Painted, as v1's: the spread of brightness across one building's walls is 23% to 68% (median per
  window). The limit for baked light is 5%.
- **Cars.** By eye, at least one painting has parked cars (the Grund car park). Not measured.

### 13.2 Three ways of using a painting

Sheets, four columns (code art, light transfer, painting with its light removed, painting as painted):
`v2/docs/img/test_detail_t1_levels_1.jpg`, `test_detail_t1_levels_2.jpg`. Whole blocks and close views of the
light transfer: `test_detail_t1_blocks.jpg`, `test_detail_t1_close_1.jpg`, `test_detail_t1_close_2.jpg`.
Numbers: `<data>/v2/test/bakeoff/detail/checks/T1.json`. The two four-column sheets were made again in
section 14 with the later version of light removal; the figures in this table are the first version's.

| | Even light (limit 5%) | Lines | How it looks |
|---|---|---|---|
| **Light transfer** (section 12.2) | 0.5% to 1.6% | The code's, untouched | Truer colours, a little roof texture. Still reads as the code art, and duller than it. Not worth its cost. |
| **Painting with its light removed** (`detail.delit`, a first rough version) | 2.0% to 14.4%; worst single building 37% | The painting's own inside each face, the code's on the borders | Keeps the painted windows, dormers and stone. Pale, and messy where small houses crowd and placement is unsure. |
| **Painting as painted** | 23% to 68% | 86% to 89% | By far the best looking. Fails both rules it would have to pass. |

### 13.3 What this means

- The transfer I proposed, colour and fine texture only, does what it was built to do and is not the answer:
  what makes the painting good is exactly what it leaves out.
- The paint route is open again on better evidence than Phase 2 had. The gap is now specific: remove the
  painted light, and close 3 to 10 points of line score.
- Gate G2 stands as decided (method A). Nothing here changes a layer.

### 13.4 Not verified

- No car detection was run on the 24 paintings.
- Nothing was seen in the viewer, at night, or on tiles. Seams between neighbouring paintings (the Bock
  overlaps the abbey's block) were not measured.
- Whether the model paints evenly lit when asked, from this input, is untested: these were painted with v1's
  own prompt. The pilot of Phase 2 asked for even light but from the wrong input.
- The full build and its gates were not run; no layer, check or threshold changed.

### 13.5 Open questions

41 is half answered: fresh paintings are sharp, and the light transfer of them does not read as v1.

43. **Next step on the paint route.** (a) Paint the same six blocks once more asking for even light, about
    $0.70, to learn whether the model can leave the light out itself; (b) work on removing the light and on
    placement in code, free; (c) stop here and put the effort into the code art. (a) and (b) can go together.
44. **If paintings are used, G2 is reopened** (method A was chosen when the paintings were plain). That is the
    owner's decision, after a result that passes the light and line rules on these six blocks.

## 14. After the trial: free work on the paintings' light, and the even-light repaint quoted (21 November, $0)

Branch `v2-phase3-evenlight`. **Spent: $0.** No pod. One quote recorded, q0017, **not approved**.

The owner's decision on question 43: "Even-light repaint + free fixes".

### 14.1 Free work on removing the painted light (`detail.delit`)

Tried on T1's 24 paintings. What changed and what it measured:

| Change | Result |
|---|---|
| **Tint.** A shaded wall now takes its lit neighbour's colour; a pixel keeps its tint relative to its own face's. | Kept. The washed-out grey of the first version is gone: stone is stone-coloured, windows stay dark and blue. |
| **Windows left out of a wall's tone** (pixels about half as bright as their surroundings). Without it, a wall with windows comes out 11% brighter than a plain one (the tool's test). | Kept, because the fault it fixes is real. But my evenness figure got worse with it: 9% to 19% (median per window) against 2% to 13% without. That figure takes the median of a wall including the windows painted on it, so it counts drawing as light; I did not change the figure to suit the result. |
| **Cast shadows from the 3D model** for the aerial photo's sun (`detail.photo_shadow`), to level the two sides of a shadow's edge apart. | Kept, small effect (at most 2 points on the windows tried). The paintings' light is mostly whole walls shaded by direction and dark ground, and the ground is the code's anyway. |
| **Placing the whole window first**, then each building. | Reverted. The line score of the placed paintings fell from 92.0% to 89.7%. |

Where that leaves it: the result looks clearly closer to v1 (`v2/docs/img/test_detail_t1_levels_1.jpg`,
`test_detail_t1_levels_2.jpg`, third column) and does not pass. Even light is over the 5% limit on every
window by the figure above, and the build's own shadow gate has not been run on it. Lines are unchanged:
92.0% of building edges and 86.0% of window rows after placement, against 95%.

Also seen on the sheets: a large part of v1's look is its rock faces and trees, which this method leaves to
the code art. They are not in the trial.

### 14.2 The even-light repaint, quoted: T2

T1 again, the same inputs and the same seeds, with one thing changed: the prompt adds "Evenly lit with flat
light: no shadows, no shading from one side, nothing that moves." So each painting has T1's as its pair.

| Quote | GPU | Expected | Worst case | Phase 3 after it, worst case |
|---|---|---|---|---|
| q0017 | RunPod A100 SXM, secure, $2.19/h (read 21 Nov) | $0.72 (T1 took 19.2 min) | $1.09 (30 min cap) | $5.31 of $8 left |

What it answers: whether the model leaves the light out itself when asked, given the input it was trained
on. Phase 2's pilot asked the same of the plain code render, and 10 of its 16 paintings were evenly lit. If
it does, light removal in code has far less to do; if it does not, the remaining road is training a style
model on evenly lit targets (the stopped jobs C1 to C3 of Phase 2, about $10 at their quotes).

### 14.3 Not verified

- The full build and its gates were not run; no layer, check or threshold changed. The tool's and the
  ledger's tests pass (49).
- No car detection on the paintings; nothing seen in the viewer or on tiles; seams between neighbouring
  paintings not measured.

### 14.4 Open questions

43 is answered ("Even-light repaint + free fixes"). 44 stands.

45. **Approve q0017** (T2, expected $0.72, worst case $1.09)? (Answered on 22 November: approved; it ran,
    section 15.)
46. **Rock faces and trees.** Should the trial after this one let a painting reach the cliffs and the trees
    too, since they carry much of v1's look? It would mean those layers also need a way to stay evenly lit.

## 15. The even-light repaint ran: T2 (22 November, $0.67)

Branch `v2-phase3-evenlight`. The owner approved q0017 on 22 November 2026 ("do both", to the commit of this
branch and the quote). **Spent: $0.6673** (worst case $1.09). Pod `27w1mnmuztvx36`, A100 SXM secure at
$2.19/h, 18.1 minutes, 24 of 24 paintings at 17.7 s each, terminated; the account lists no pod of ours
(`luxembourgish-asr-pilot` untouched).

| | |
|---|---|
| Phase 3 | $2.2679 of $8 spent, $5.7321 left, nothing committed |
| Reconciled | by account balance: $5.9785 billed in all against $5.9839 in the ledger (the billing lines could not be read, as on 21 November) |

**The answer is no.** Asked for even light, the model paints the same picture with the same light.

| Measure (T1 as v1 painted, T2 even light asked; same input and seed) | T1 | T2 |
|---|---|---|
| Painted light: spread of a building's wall faces, median per painting, range over the 24 | 23% to 68% | 12% to 82% |
| The same, mean of the 24 paintings | 46.5% | 44.6% |
| Paintings where T2 is the more even of the pair | | 13 of 24 |
| Mean difference between the two paintings of a pair (of 255) | | 5 to 14 |
| Lines as painted: building edges, the two candidates (limit 95%) | 87.9%, 86.2% | 87.5%, 85.6% |
| Lines as painted: window rows | 89.1%, 87.7% | 88.8%, 87.5% |
| Lines after placement per building: building edges | 92.0%, 91.0% | 89.7%, 91.3% |
| Lines after placement per building: window rows | 86.0%, 85.3% | 85.0%, 84.3% |
| Light removed in code (`detail.delit`), median per window, six windows (limit 5%) | 9% to 19% | 7% to 18% |

By eye it is the same: the cast shadows on the ground, the shaded sides of the buildings and the dark side of
the trees are in the same places in both runs. The sentence that was added changes a tree's outline here and
a dormer there, not the light.

Why, as far as this shows: the light is in the input. The first control image is v1's capture, which is the
aerial photo on the 3D buildings, with the sun of the day the photo was flown. The model was trained to ink
what it is given, and it does. Phase 2's pilot got 10 evenly lit paintings of 16 with the same sentence
because its input, the code render, had no light in it; those paintings were plain for the same reason.

Sheets: `v2/docs/img/test_detail_t1_t2_close_1.jpg`, `_close_2.jpg` (four columns: T1 as painted, T2 as
painted, T2 with its light removed in code, the code art; the last two under a preview sun),
`test_detail_t1_t2_blocks_1.jpg` to `_3.jpg` (the six whole blocks, T1 beside T2), and T2's own
`test_detail_t2_blocks.jpg`, `_close_N.jpg`, `_levels_N.jpg` as for T1. Numbers:
`<data>/v2/test/bakeoff/detail/checks/T2.json`, `pairs_T1_T2.json` (`python -m v2.bakeoff detail --source T2`;
the pair comparison is `detail.pairs`).

### 15.1 What it leaves

- **The prompt is not a lever for light.** Neither is light removal in code so far (7% to 19% against 5%).
- **The input is.** Two ways to give the model an input without the photo's light, both untried:
  1. Take the photo's light out of the capture before painting (the cast shadows are known from the 3D model
     for the photo's sun, `detail.photo_shadow`; the shaded faces by their direction). Free to prepare; one
     more run of about $0.70 to see what the model paints from it. The risk: the capture loses detail where
     the shadow was, and the model may shade walls on its own.
  2. Train a style model on evenly lit targets (Phase 2's stopped jobs C1 to C3, about $10 at their quotes;
     Phase 3 has $5.73 left, so it would need the owner's word on the budget too). Its targets would have to
     come from somewhere evenly lit and rich, which is the same open problem.
- **Or stay with code art** (gate G2, method A, stands) and bring more of v1's richness into it by code.

### 15.2 Not verified

- The full build and its gates were not run; no layer, check or threshold changed. The tool's and the
  ledger's tests pass (50).
- No car detection on T2's paintings; nothing seen in the viewer, at night or on tiles; seams between
  neighbouring paintings not measured; the build's own shadow gate not run on a painting.
- The pair figures are my own measure (`detail.flat_by_part`), which counts windows drawn on a wall as light.
  It is the same measure on both runs, so the comparison holds; the level does not stand for the gate's.

### 15.3 Open questions

44 and 46 stand.

47. **What next on the paint route?** Even the input and paint once more (about $0.70), stop the paint route
    and stay with code art, or something else? (Answered on 22 November: "Even the input, then quote",
    section 16.)

## 16. The input evened, and the next repaint quoted: T3 (22 November, $0)

Branch `v2-phase3-eveninput`. **Spent: $0.** No pod. One quote recorded, q0018, **not approved**. PR #16 was
merged first, on the owner's "Merge once CI passes" (CI green on both commits).

The owner's decision on question 47: "Even the input, then quote".

### 16.1 A correction to section 15

Section 15 said the light is in the input. Measured, that is half of it. By the same measure as the
paintings (the spread of a building's wall faces, median per window), over the same 12 inputs:

| | Spread of wall faces |
|---|---|
| v1's capture, the model's input | 13% to 43%, mean 24% |
| T1's paintings of it | 23% to 68%, mean 46% |

So the photo carries the light, mildly, and the style model about doubles it. v1's style model learned that
from v1's own pictures, which were painted with strong light. Evening the input removes what the model
starts from; it does not remove the habit.

### 16.2 The evened capture (`detail.even_capture`)

Nothing is redrawn. A piece of the capture is made brighter as a whole and keeps its own texture.

- **Buildings.** On each building the wall faces, and separately the roof faces, are compared with the
  faces the photo's sun lit most. A face is raised to their tone, but by no more than the sun's direction
  explains (with a fixed allowance): a face turned from the sun, or one the 3D model puts in cast shadow for
  that sun. A dark face that faced the sun is left dark, since that is its material. Nothing is darkened.
- **Ground.** Where the 3D model expects a shadow and the photo is darker than the open ground beside it,
  the patch takes that ground's colour and keeps its own detail, softened.
- **Not touched:** trees, the cliffs, water. They are not in the painted layers of this trial.

| Over the 12 inputs | |
|---|---|
| Faces raised | 2,188 of 6,488 |
| Ground shadow patches lifted | 2,547 (1.8% to 7.0% of a window) |
| Spread of wall faces, capture | 13% to 43%, mean 23.7% |
| Spread of wall faces, evened capture | 6% to 31%, mean 13.1% |

It is roughly halved, not gone. What is left, as far as I can tell from the sheets: faces of different
materials on one building, which the measure counts and which should stay; faces the sun model does not
explain; and two windows that hardly moved (the cathedral close up at 31%, Clausen close up at 19%).

Faults seen on the sheets: the lifted ground patches are flatter and greyer than the ground beside them, a
few with a visible outline; one dark glass building in the Grund came out pale (the model has it in cast
shadow); some wall faces with a tree photographed on them stay as they were.

Sheets, each whole block, the capture beside the evened capture: `v2/docs/img/test_detail_evenin_inputs_1.jpg`
to `_3.jpg`. Numbers: `<data>/v2/test/bakeoff/detail/inputs_even.json` (`python -m v2.bakeoff inputs even`).

### 16.3 The repaint, quoted: T3

T2 again with one thing changed: the first control image is the evened capture. The line layout, the prompt
(with the even-light sentence) and the seeds are T2's, so each painting has T2's as its pair.

| Quote | GPU | Expected | Worst case | Phase 3 after it, worst case |
|---|---|---|---|---|
| q0018 | RunPod A100 SXM, secure, $2.19/h (read 22 Nov) | $0.68 (T2 took 18.1 min) | $1.09 (30 min cap) | $4.64 of $8 left |

What it answers: whether the model paints less light when it is given less. If the paintings come out near
the input's 13%, the input is the lever and can be worked on further for free. If they come out near T2's
45% again, the habit is in the style model, and the paint route needs a model trained on evenly lit
pictures or ends here.

### 16.4 Not verified

- The full build and its gates were not run; no layer, check or threshold changed. The tool's and the
  ledger's tests pass (53).
- Whether the model accepts the evened capture as it does the capture: the lifted patches look less like a
  photo, and it was trained on photos. Only the run shows that.
- The evening's settings were chosen on two blocks (cathedral and Grund) by eye and by the measure above,
  then applied to all six unchanged.

### 16.5 Open questions

44 and 46 stand.

48. **Approve q0018** (T3, expected $0.68, worst case $1.09)? (Answered on 22 November: approved; it ran,
    section 17.)

## 17. The repaint from the evened input ran: T3 (22 November, $0.72)

Branch `v2-phase3-eveninput`. The owner approved q0018 on 22 November 2026 ("Approve q0018"). **Spent:
$0.7196** (worst case $1.09). Pod `qi53z00a2kt5yf`, A100 SXM secure at $2.19/h, 19.5 minutes, 24 of 24
paintings at 21.7 s each, terminated; the account lists no pod of ours (`luxembourgish-asr-pilot` untouched).

| | |
|---|---|
| Phase 3 | $2.9875 of $8 spent, $5.0125 left, nothing committed |
| Reconciled | by account balance: $6.6981 billed in all against $6.7035 in the ledger (the billing lines could not be read, as before) |

**The answer is no again.** Given an input with half the light, the model paints as much light as before.

| Measure (T2 from the capture, T3 from the evened capture; same layout, prompt and seed) | T2 | T3 |
|---|---|---|
| The input: spread of a building's wall faces, mean of the 12 | 23.7% | 13.1% |
| The paintings: the same, median per painting, range over the 24 | 12% to 82% | 25% to 90% |
| The paintings: mean of the 24 | 44.6% | 47.6% |
| Paintings where T3 is the more even of the pair | | 10 of 24 |
| Mean difference between the two paintings of a pair (of 255) | | 13 to 30 |
| Lines as painted: building edges, the two candidates (limit 95%) | 87.5%, 85.6% | 89.1%, 86.8% |
| Lines as painted: window rows | 88.8%, 87.5% | 88.8%, 88.5% |
| Lines after placement per building: building edges | 89.7%, 91.3% | 91.4%, 90.4% |
| Lines after placement per building: window rows | 85.0%, 84.3% | 86.3%, 84.5% |
| Light removed in code (`detail.delit`), median per window, six windows (limit 5%) | 7% to 18% | 5% to 19% |

The paintings did change with the input (a pair differs by 13 to 30 of 255, against 5 to 14 when only the
prompt changed), so the model reads the input. What it does not take from it is the light: the cast shadows
on the ground and the shaded sides of the buildings are there in both runs, in the same direction. With
section 16.1 this settles where the light comes from: v1's style model paints it, because the pictures it
learned from have it.

Sheets: `v2/docs/img/test_detail_t2_t3_close_1.jpg`, `_close_2.jpg` (four columns: T2 as painted, T3 as
painted, T3 with its light removed in code, the code art; the last two under a preview sun),
`test_detail_t2_t3_blocks_1.jpg` to `_3.jpg` (the six whole blocks, T2 beside T3), and T3's own
`test_detail_t3_blocks.jpg`, `_close_N.jpg`, `_levels_N.jpg`. Numbers:
`<data>/v2/test/bakeoff/detail/checks/T3.json`, `pairs_T2_T3.json` (`python -m v2.bakeoff detail --source T3`).

### 17.1 Where the paint trial stands after three runs ($2.09 in all: T1, T2, T3)

- **What works:** given v1's capture and v2's lines, v1's style model paints v2's scale sharply and in v1's
  look.
- **What does not:** its light. The prompt does not move it (T2), the input does not move it (T3), and
  removing it in code reaches 5% to 19% against the 5% limit. After placement the lines reach 84% to 92% against 95%.
- **What is left to try on this route** is a style model that never learned the light: trained on evenly
  lit pictures. Phase 2 quoted that at about $10 (jobs C1 to C3, stopped); Phase 3 has $5.01 left, so it
  needs the owner's word on the budget, and it needs evenly lit pictures as rich as v1's to learn from,
  which do not exist yet. The nearest thing to them is these paintings with their light removed in code,
  which do not pass the checks themselves.
- **The other route** is the one gate G2 chose: code art, made richer in code. That work is paused on the
  owner's word.

### 17.2 Not verified

- The full build and its gates were not run; no layer, check or threshold changed. The tool's and the
  ledger's tests pass (53).
- No car detection on T3's paintings; nothing seen in the viewer, at night or on tiles; seams between
  neighbouring paintings not measured; the build's own shadow gate not run on a painting.
- The spread figures are my own measure (`detail.flat_by_part`); the same on every run, so the comparisons
  hold, the level does not stand for the gate's.
- One pair moved a great deal (Pfaffenthal close up, second candidate: 12% in T2, 78% in T3). I did not
  look into why; it is one of 24 and is in the figures above.

### 17.3 Open questions

44 and 46 stand.

49. **What now for the paint route?** Stop it and stay with code art; or look at what training a style
    model on evenly lit pictures would take (a plan and a quote first, nothing paid); or something else? (Answered on
    22 November: "Plan the training route", section 18.)

## 18. The training route, planned; and a free finding that comes before it (22 November, $0)

Branch `v2-phase3-trainplan`. **Spent: $0.** No pod, no quote. PR #17 was merged first, on the owner's "Merge
once CI passes" (CI green on both commits). The owner's decision on question 49: "Plan the training route".

### 18.1 A mistake in T3's inputs, found while planning

`detail.even_capture` limits how far a face is raised by what the photo's sun explains. I gave it the sun in
the camera's frame; a window's normals are east, north, up. So the limit was worked out with a wrong sun.

- What it changed, measured by making the inputs again with the right sun (in a scratch folder; the inputs
  T3 used are kept as they were): the spread of wall faces would have been 14.8% on average instead of the
  13.1% T3 was given; the two sets differ by 2.2 of 255 on average, on 14% of the pixels.
- What stands: section 17's figures were measured on the inputs actually used, and those were, if anything,
  slightly more even than the correct ones. T3's answer does not change.
- What was wrong in the text: section 16.2's "by no more than the sun's direction explains" was true only of
  that wrong sun.
- The same slip is in `detail.lit`, the preview sun of the sheets since section 12: it lit the art from a
  direction no June sun has. It is a preview on sheets only; no number uses it.
- Both are fixed (`detail.photo_sun`, `detail.lit`). Sheets made before the fix were not made again.

### 18.2 The finding: the paintings we have can pass the build's checks of a painting

Until now I measured the paintings' light with my own figure. The build has its own filter for a painting,
from Phase 2 (`paintcheck`: on every building, faces turned different ways within 5% of each other; 95% of
building edges and of window rows on a drawn line). I ran it, at $0, on T1's 24 paintings in four states
(`python -m v2.bakeoff targets`, `detail.target`):

| State of the painting | Even light: paintings with no failing building | Buildings failing | Lines: windows passing both, of 12 close ups |
|---|---|---|---|
| As painted, placed per building | 0 of 24 | 1,149 of 2,114 | 0 (edges 83% to 95%, window rows 78% to 98%) |
| Light removed in code (`detail.delit`) | 0 of 24 | 772 | 1 (edges 96% to 99%, window rows 78% to 96%) |
| And each building's sides levelled (`detail.level`) | 23 of 24 | 1 | 1 |
| And the code art's own windows drawn in | 23 of 24 | 1 | **12 of 12** (edges 96% to 99%, window rows 97% to 99%) |

What it means and what it does not:

- **Levelling passes the even-light check by construction.** It multiplies each side of a building by one
  factor so the sides' medians agree, on the very pixels the check measures. It says nothing about light
  left inside a side (the foot of a wall darker than its top, the edge of a painted shadow). The eye and the
  viewer's moving light have to judge that; neither has yet.
- **Edges pass because the code's ink is on the borders, window rows because the code's windows are drawn
  in.** The painting supplies what is between: stone, slate, dormers, colour.
- **Faults seen on the sheets:** the painting's own windows still show beside the code's (doubled windows,
  clearest on the cathedral); trees the model painted in front of a wall stay on it as pale lace; some
  patches are washed out; dense old-town roofs are untidy where painting and model disagree.
- **Not checked:** cars (the detector), seams between neighbouring paintings, the build's own gates, the
  viewer, night.

Sheets (as painted, levelled, with the code's windows, code art; none of them lit):
`v2/docs/img/test_detail_targets_t1_1.jpg`, `_2.jpg`. Numbers:
`<data>/v2/test/bakeoff/detail/checks/targets_T1.json`.

### 18.3 The plan

Training a style model needs evenly lit pictures to learn from. Section 18.2 is where they would come from,
so the first step is the same whether a model is trained or not.

| Step | What | Cost |
|---|---|---|
| 1 | **Finish the picture in code.** Take out the painting's own windows where the code's are drawn, take the painted trees off the walls, run the car detector, measure seams, put the six blocks in the viewer under the moving light, by day and at night. | $0 |
| 2 | **The owner looks.** If the six blocks look right and pass, the paintings are usable as they are, with no training: go to step 5. | $0 |
| 3 | **Training pictures.** Phase 2 set at least 60 pairs; there are 12 places now. Paint Phase 2's 80 training crops from v1's capture, two candidates each (160 paintings at about 20 s), and run step 1 on them. | about $2.40, worst case about $2.90 |
| 4 | **Train and try.** Rank 16, 2,000 steps (Phase 2's jobs C2p and C2 at their quotes: $5.62, worst case $6.19), then the six blocks painted with the new model ($0.70, worst case $1.09). | about $6.30, worst case about $7.30 |
| 5 | **The test area.** All 107 windows painted (Phase 2's job C3: $1.61, worst case $2.15, with either model), through step 1, built and gated. | about $1.60, worst case $2.15 |

- **Training route in all (steps 3 and 4): about $8.70, worst case about $10.20.** Phase 3 has $5.01 left.
  Phase 2's line, where this training was first planned, has $13.28 unspent of its $17. Moving money between
  lines is the owner's decision.
- **These are estimates from earlier runs' times and prices**, not quotes. Each paid step would get its own
  quote at the live price before it runs.
- **What training would add, and what it would not.** A model that learned from evenly lit pictures should
  need less correction in code, and should not paint shadow edges inside a wall. It would still need the
  code's lines and windows, and its pictures would still go through step 1. Phase 2's pilot is the only
  evidence on a painter asked for even light: 2 of 16 paintings passed. I cannot put a number on the odds.
- **My recommendation: step 1, then step 2, before any money.** It is free, the training needs it anyway,
  and it may show that no training is needed.

### 18.4 What using paintings would mean

- Gate G2 chose method A, all code art, for the whole city. Art made from paintings is not method A, so it
  would reopen G2 (question 44). Nothing here changes G2.
- The paintings are made from the aerial photo. Whether its licence covers this use has not been checked.
- The cliffs and the trees stay code art in all of this (question 46).

### 18.5 Not verified

- The full build and its gates were not run; no layer, check or threshold changed. The tool's and the
  ledger's tests pass (54).
- T2's and T3's paintings were not put through section 18.2's check, only T1's.
- The times in the plan are from T1 to T3 (A100) and from v1's own training (H100); the two were not
  measured on the same machine.

### 18.6 Open questions

44 and 46 stand.

50. **Step 1 (free): finish the picture in code and show the six blocks in the viewer?** (Answered on 22 November:
    "Do the free step", section 19.)

## 19. Step 1 done: the picture finished in code, checked, and in the viewer (22 November, $0)

Branch `v2-phase3-trainplan`. **Spent: $0.** No pod. The owner's decision on question 50: "Do the free step".
The same day the owner asked for other viewing angles after v2: `PLAN_V2.md` section 10.1.

### 19.1 What changed in the picture (`detail.target`)

- **The painting's own windows are left out.** On a wall, what the painting drew darker than the wall (its
  glazing, closed over the bars) is not used. So a wall has one set of windows, the code art's.
- **A tree the model painted in front of a wall is left out** too.
- **What shows in both places** is the code art in the painting's colours (the light transfer of section 12),
  not the code art's own colours. So no pale patches.
- Then as before: each building's sides levelled, the code art's windows drawn in.

The two sheets of section 18.2 were made again with this version (`test_detail_targets_t1_1.jpg`, `_2.jpg`);
the table there is the first version's.

### 19.2 The checks, on T1's 24 paintings made into pictures this way

| Check | Result |
|---|---|
| Even light (the build's check of a painting, 5% per building) | **24 of 24 pass.** 0 of 2,114 buildings fail; the worst is 4.3%. By construction (section 18.2). |
| Lines (95% of building edges and of window rows), 12 close ups | **12 of 12 pass.** Edges 96.6% to 99.0%, window rows 98.9% to 100%. |
| Vehicles (the build's detector, threshold 0.10) | **22 of 24 pass, 2 fail.** Four hits in two pictures, scores 0.10 to 0.17. By eye three are not vehicles (two roof fittings, one small house) and one may be a car the model painted on a roof-level car park. As the rule stands they fail. |
| Seams | **Not measurable as seams, and what makes one is large.** No two paintings of the trial are neighbours. Measured instead: how far one building's brightness differs between two paintings of it. Between the two candidates of a window: 12.6% at the median, 35% for the worst tenth, and 76% of 1,657 walls and roofs differ by more than 5%. Between the two scales of a block: 11.5% at the median. |

So the two things the paintings failed three paid runs on, light and lines, now pass. What does not is new
and is about putting pictures side by side: **each painting gives a building its own colour.** In the viewer it
shows as a straight line through a building where the close-up picture sits inside its block.

### 19.3 In the viewer

`detail.variant_release` makes a copy of the built release in which only the colour of the buildings and
structures layers over the six blocks is the pictures'; everything else is linked. Depth, normals, windows,
light and night are the release's own, so the viewer's moving sun and its night fall on the pictures as on
the code art. The real release is not touched (the tool's test proves it on a made-up release).

```sh
export ISOLUX_DATA=/Users/amirdaraee/00/projects/isometric-luxembourg/data
.venv/bin/python -m v2.view test_painted --port 5175      # Ctrl-C stops it
# the cathedral:  http://localhost:5175/?x=60368&y=33056&z=1&hour=13&date=2026-06-24
# the Grund:      http://localhost:5175/?x=62944&y=34176&z=1&hour=10&date=2026-06-24
# the palace (x=61664&y=32944), the Bock (x=64096&y=33808), Pfaffenthal (x=64592&y=32368), Clausen (x=66576&y=34800)
# the code art, for comparison:  .venv/bin/python -m v2.view test      (port 5174, the same addresses)
```

Screenshots: `v2/docs/img/test_detail_viewer_cathedral_day.jpg`, `test_detail_viewer_cathedral_night.jpg`,
`test_detail_viewer_grund_morning.jpg`.

What I saw in them: the pictures take the viewer's sun and cast shadows by day, and its night; the painted
stone and slate read as v1's; the line between the two scales of a block is visible on the buildings it
crosses; dense roofs are untidy where painting and model disagree.

### 19.4 What it means for the plan (section 18.3)

- Step 1 is done except for one thing it turned up: a building's colour has to be chosen once, for all
  paintings that show it, instead of by each painting. That is a change in code, at $0, and it comes before
  any more painting or any training.
- The two vehicle hits need a rule: repaint such a picture with another seed, or take the building from the
  code art.
- Training is not needed for light or lines. Whether it is needed at all depends on how the six blocks look
  to the owner (step 2).

### 19.5 Not verified

- The copy in the viewer is not a build: none of the build's gates ran on it (layers, shadows, seams,
  vehicles on tiles, independence).
- Zoomed far out the viewer shows merged tiles, which were not remade: there it is the code art.
- Only the first candidate of T1 is in the viewer. T2's and T3's paintings were not made into pictures.
- The golden-hour screenshot was taken and not looked at. The night screenshot shows the blue of night on the
  pictures; I did not check lit windows against the code art's night.
- The full build was not run; no layer, check or threshold changed. The tool's and the ledger's tests pass
  (56).

### 19.6 Open questions

44 and 46 stand.

51. **How do the six blocks look in the viewer?** This is step 2 of the plan, and it is the owner's eye.
    (Answered on 22 November: "looks good".)
52. **One colour per building (free), next?** (Answered on 22 November: "go ahead", section 20.)

## 20. One colour per building, and a guard for faces the painting got wrong (22 November, $0)

Branch `v2-phase3-onecolour`. **Spent: $0.** No pod. PR #18 was merged first, on the owner's "yes" (CI green on
its three commits). The owner on the six blocks in the viewer: "looks good"; on the colour fix: "go ahead".

### 20.1 What changed

- **One colour per building** (`detail.part_colours`, `detail.one_colour`). Every painting of the run is placed
  first, and each says what colour it would give each building's walls and roofs. A building then takes one
  colour for all of them: the colour of the painting that shows the most of it (at equal share, the painting at
  v2's own scale). Not an average: two paintings may give two hues, and their mean is neither. Levelling then
  brings every side to that colour's brightness.
- **A building is never split between two paintings** (`detail.variant_release`). In the viewer's copy a
  building that lies whole inside a block's close-up is taken from the close-up, any other from the block's
  painting.
- **A guard: a face the painting shows in two tones is not taken from it** (`delit`'s `two_tone`, 0.25: a
  quarter brighter at one end than the other). Found on the Grund block after the colour fix: at half scale the
  painting drew one building about 45 px from where the 3D model has it, so the model's roof read the
  painting's ground and the shadow painted on it, and came out as a blue patch with a hard edge. The same guard
  catches a painted shadow's edge the model did not predict. Where it acts, the code art shows in the
  building's painted colour.

### 20.2 The checks, on T1's 24 paintings made into pictures this way

| Check | Section 19 | Now |
|---|---|---|
| Even light (5% per building) | 24 of 24 | **24 of 24**; 0 of 2,114 buildings fail, the worst 2.6% |
| Lines (95%), 12 close ups | 12 of 12 | **12 of 12**; edges 96.6% to 99.2%, window rows 99.1% to 100% |
| One building in two paintings, the two candidates: difference of brightness, median | 12.6% | **1.2%** |
| The same, the worst tenth | 35% | **7.0%** |
| The same, share of walls and roofs over 5% (1,657 of them) | 76% | **15%** |
| One building at the two scales of a block, median (403 walls and roofs) | 11.5% | **1.8%**; 19% over 5% |
| Vehicles (the build's detector, threshold 0.10) | 2 of 24 fail | **3 of 24 fail**, one hit each, scores 0.11 to 0.15 |

- **What the guard costs.** Of the painted surface, 33.5% is not taken from the painting (faces in two tones:
  2,282 of 19,066). It differs widely: 11% to 16% on Pfaffenthal's pictures, 77% and 82% on the Bock's two
  close ups, which have few buildings and much of each in the painting's shade. There the picture is mostly
  the code art in painted colours.
- **The vehicle hits.** Two are the same spot in both candidates of one Clausen block ("a parked car", 0.11
  and 0.13), so it is on what the two share; I have not looked at what it is. The third is the roof-level car
  park in the Grund of section 19 ("a truck", 0.15). As the rule stands, three pictures fail.
- **Still by construction.** Even light passes because levelling makes it pass, and one colour makes two
  paintings alike in brightness by the same means. What the eye sees inside a face is not in these numbers.

Sheets made again: `v2/docs/img/test_detail_targets_t1_1.jpg`, `_2.jpg`. Screenshots of the viewer made
again: `test_detail_viewer_grund_morning.jpg`, `test_detail_viewer_cathedral_day.jpg` (its trees had not
loaded in my test browser when it was taken), `test_detail_viewer_cathedral_night.jpg`. Numbers:
`<data>/v2/test/bakeoff/detail/checks/targets_T1.json`, `seams_T1.json`, `cars_T1.json`.

### 20.3 In the viewer

The copy for the viewer was made again (`python -m v2.view test_painted --port 5175`, addresses in section
19.3). What I saw on the cathedral and Grund blocks: the straight line through buildings is gone; the blue
patch on the Grund roof is gone; buildings keep one colour. Faults still there: a faint check pattern on a
few pale walls; untidy small roofs in the densest part of the Grund block. I did not look at the other four
blocks in the viewer.

### 20.4 Where the paint route stands

- On the six blocks, pictures made from v1-style paintings now pass even light and lines, sit side by side
  with one colour a building, and take the viewer's moving light. All of it at $0 after the three paid runs
  ($2.09).
- Not done: the vehicle rule (three pictures); the build's own gates on tiles made this way; real neighbours
  (the trial's six blocks do not touch, so seams between windows are still a forecast from one building in
  two paintings); the far-zoom tiles; night checked against the code art's.
- The next real test is step 5 of the plan (section 18.3): the whole test area, all 107 windows painted and
  put through this, built and gated. About $1.60, worst case $2.15, with its own quote. Phase 3 has $5.01
  left. It would be art that is not method A, so it comes with question 44 (gate G2).
- Other viewing angles (`PLAN_V2.md` 10.1) weigh on that choice: this route needs paintings per direction.

### 20.5 Not verified

- The full build and its gates were not run; no layer, check or threshold changed. The tool's and the
  ledger's tests pass (59).
- The guard's threshold (0.25) was chosen on two pictures by eye, against 0.35, and applied to all.
- T2's and T3's paintings were not made into pictures.

### 20.6 Open questions

44 and 46 stand.

53. **Paint the whole test area this way** (a quote first, about $1.60), or stop here with the six blocks?

### 20.7 After the owner looked closely: a mistake of mine, and what the faults are (22 November, $0)

The owner sent four close views of faults: wrong patches on a Grund building and dormers with no windows;
the cathedral apse's windows incomplete; windows in the wrong place on its tower; odd marks on its roof.
And asked: "I think the model try to add every detail and this will lead into some irregularities, you
think?"

**A mistake of mine.** Sections 17.2, 19.2 and 20.4 say that no two paintings of the trial are neighbours
and that the six blocks do not touch. That is wrong. Five pairs of blocks overlap on the map:

| Blocks | Overlap, share of a block |
|---|---|
| Grund and the Bock | 36% |
| Cathedral and the palace | 35% |
| The Bock and Pfaffenthal | 23% |
| The palace and Grund | 15% |
| Grund and Pfaffenthal | 2% |

- What it did: the viewer's copy laid the blocks one over the other, so a building in an overlap was half
  one painting and half another. That is the patchy Grund building of the owner's first view.
- Fixed (`detail.variant_release`): a building two blocks show comes from the block that shows the most of
  it. The viewer's copy was made again; that building is now one painting's throughout.
- What it gives: a seam measure on real neighbours (`detail.seams`, "two blocks"). One building in two
  blocks' paintings differs in brightness by 1.1% at the median, 4.9% for the worst tenth; 9% of 220 walls
  and roofs differ by more than 5%.

**The other faults are one thing.** The painting and the 3D model each describe the building's details, and
they do not agree. The painting draws what the aerial photo shows: every window, dormer, skylight and
hatch, a little off the model's place. The model has its own windows and dormers, from the data and from
rules. The picture mixes them: surfaces from the painting, windows and lines from the model.

| The owner's view | Cause |
|---|---|
| Dormers with no windows | The painting's own windows are left out (section 19.1), and the code art draws no windows on dormers. So nothing draws them. |
| The apse's windows incomplete; the tower's in the wrong place | The same. The code art has fewer windows there than the building. The painting's were left out, and their frames remain as faint shapes. |
| Odd marks on the roof | The painting's skylights and hatches from the photo, kept; and the model's dormers beside the painting's. |
| A fine dotted pattern in shaded places | Not in the pictures (seen unlit, they do not have it). So it comes from the viewer's light. Not compared with the code art in the viewer. |

So the owner's reading is right, as far as this shows: the more detail the painting adds, the more places
it can disagree with the model. Where the two agree the picture is good; every fault above is a place where
they do not.

### 20.8 Open question

54. **Whose details?** (a) The painting gives surfaces only (stone, slate, colour); every window, dormer and
    roof fitting is the model's, and the model gets the ones it lacks (windows on dormers; the real windows
    of landmarks, from a hand-made file as their materials are). (b) The painting's details are kept where a
    face is clean, and the model's windows are not drawn there. (c) Stop the paint route. (Answered on 22 November:
    "Model's details, painted surfaces", section 21.)

## 21. The model's details, the painting's surfaces (22 November, $0)

Branch `v2-phase3-surfaces`. **Spent: $0.** No pod. PR #19 was merged first, on the owner's "Merge once CI
passes" (CI green on both commits). The owner's decision on question 54: "Model's details, painted surfaces".

### 21.1 What the picture is now (`detail.target`, mode "surface")

- **From the painting:** each building's colour, walls and roofs (one colour a building, section 20), and the
  fine texture of its plain surfaces, gently.
- **Not from the painting:** anything it drew as a thing of its own on a face. A window, a dormer, a skylight,
  a hatch, a shadow's edge: wherever a face, looked at a few pixels wide, is brighter or darker than its own
  tone, the painting's texture is left out there with a margin, softly, so no outline of it stays.
- **From the code art:** every window, door, shutter, dormer, quoin, course and line, and the coursing and
  slating it draws itself, in the painting's colour.
- The earlier way (the painting's own drawing kept, sections 19 and 20) is still in the tool as mode
  "drawing".

### 21.2 The checks, on T1's 24 paintings made into pictures this way

| Check | Drawing kept (section 20) | Surfaces only |
|---|---|---|
| Even light (5% per building) | 24 of 24, worst 2.6% | **24 of 24**, worst 0.8% |
| Window rows (95%), 12 close ups | 99.1% to 100% | **99.8% to 100%** |
| Building edges (95%), 12 close ups | 96.6% to 99.2% | **94.2% to 98.0%**: above the code art's own score on every window (92.5% to 97.1%). The two under 95% are the Bock's close up, where the code art itself is at 92.5%. |
| Vehicles (the build's detector) | 3 of 24 fail | **0 of 24 fail** |
| One building in two paintings, the two candidates: median; share over 5% | 1.2%; 15% | **0.0%; 0.2%** |
| One building in two blocks' paintings (real neighbours): median; share over 5% | 1.1%; 9% | **0.1%; 1.4%** |

These pass because of what the picture now is: the code art, which passes them, in another colour. That is
the point of the choice, and it is also its price:

- **What is left of the painting is mostly colour.** On 64% of the painted surface (57% to 78% a picture) the
  painting's texture is left out as a thing. What stays is a faint grain on plain walls and roofs.
- The faults of section 20.7 are gone from the pictures: no shapes of the painting's windows, no marks on
  the roofs, one painting a building. Dormers still have no windows, since the code art draws none: that is
  the model's to add (below).

Sheets made again: `v2/docs/img/test_detail_targets_t1_1.jpg`, `_2.jpg` (as painted; the painted surface
before levelling; the picture; the code art). The viewer's copy was made again
(`python -m v2.view test_painted --port 5175`); screenshot `test_detail_viewer_cathedral_day.jpg` (its trees
had not loaded in my test browser). The two other screenshots of section 19.3 showed the earlier way and
are removed.

### 21.3 What follows from it

- **Cheaper painting.** If a painting gives colour and a faint grain, it need not be at v2's scale. At half
  scale a window covers four times the ground: the test area would take about a quarter of section 18.3's
  107 windows. Not quoted, not tried at coarser scales.
- **Other viewing angles.** A building's colour does not depend on the direction it is seen from. The colour
  table could serve every direction; only the grain would need a painting per direction, or be left out.
  Not tried.
- **The model's missing details are now the work.** The facade rules leave dormer windows for later
  (`v2/docs/specs/facades.md`, rule 13), and a church's windows are a layout, not a survey. Next, in code:
  windows on dormers; then the real windows of landmarks from a hand-made file. Each needs the test area
  built again (about an hour on the laptop) and its gates.

### 21.4 Not verified

- The full build and its gates were not run; no layer, check or threshold changed. The tool's and the
  ledger's tests pass (61).
- Only the cathedral block was looked at in the viewer after this change; the Grund block did not finish
  loading in my test browser.
- The settings for what counts as a thing were chosen on two pictures by eye, the strictest of three tried
  (the gentlest left faint shapes of the painting's windows).
- Night, far zoom and the build's gates on tiles made this way: as in section 20.4.

### 21.5 Open questions

44 and 46 stand. 53 (paint the whole test area) waits for the dormer windows.

## 22. Windows on dormers, in the model (22 November, $0)

Branch `v2-phase3-surfaces`. **Spent: $0.** No pod. This is the first of the model's missing details of
section 21.3: the owner's choice lifted the pause on code art for it.

### 22.1 The rule (`v2/data/scene/facades.py`, `dormer_fronts`; `v2/docs/specs/facades.md` rule 13)

ACT gives a dormer as a small solid on the roof with no back. Of each such solid, the largest upright face
is a dormer's front when no face of half its size looks the other way (a chimney has four sides), it stands
on the roof, and it is 0.8 to 4 m wide and at least 0.7 m high to its own eave. It gets one window, centred
and sized to the front, kept only when it fits inside the front's outline. No shutters. The fronts are
listed after every other wall, so every window that was there keeps its glass tone and its night seed.

| On the test area | |
|---|---|
| Installations in the 3D model | 3,483 |
| Dormer fronts given a window | 2,617, on 481 of 1,135 buildings |
| A front, at the median | 1.39 m wide, 1.35 m to its eave |
| Windows in all | 39,688 (37,071 before) |

### 22.2 The build

The test area was built again from the facade layout on (`python -m v2.build test g3`, 53.5 minutes of stage
time). The release is `c46716ca4c9b`; `data/v2/test/release/current.json` points at it (section 1 names the
release before it, `7c39be2ef469`, which is still on disk).

- **53 of 57 stages pass.** 255 gate entries pass. No threshold was changed.
- **New, both pass:** F26 (a dormer front is on its roof, within the rule's sizes, with one window and
  nothing else: 0 that are not), F27 (how many). F3 now asks a dormer for exactly one window with a sill of
  its own.
- **Lines with the dormer windows:** building edges 96.3%, window rows 99.8%, against 95%.
- **Two gate entries fail, both speed:** C2b, panning the viewer, 21.6 frames a second against 60; X8b,
  panning in tunnel view, 21.7 against 60. They fail the stages `check_viewer` and `check_tunnel_view`, and
  with them the summaries `g1` and `g3`.
  - Each frame's own work is 0.4 ms at the median, as on 13 November, when the same two checks measured 92
    to 120 frames a second on this machine. So the viewer is not slower: today the test browser was given
    about 22 frames a second. I ran the two checks a second time on their own, with nothing else of mine
    running: the same.
  - I do not know why the machine paced frames so today. I did not change the checks or their thresholds.
    They stay failed until they are run again and pass.

### 22.3 The six blocks on the new model

The inputs were made again from the new release, the paintings placed again, and the pictures made again in
the surfaces-only way (section 21). Even light 24 of 24 (worst 1.0%); window rows 99.8% to 99.9%; building
edges 93.8% to 98.0% (the Bock's close up under 95%, as the code art is there); 0 of 24 fail the vehicle
detector; one building in two paintings 0.0% apart at the median. The viewer's copy was made again on the
new release. Seen in the pictures themselves: the dormers of the Grund building of the owner's first view
now have windows. Not looked at in the viewer by me after this change.

### 22.4 Not done

- **A landmark's real windows** (the cathedral's apse and tower, section 20.7). The church rule is a layout,
  not a survey; the real tiers need a description by hand, landmark by landmark.
- Round and arched dormers get a rectangular window like any other.
- The two speed checks, run again.

### 22.5 Open questions

44 and 46 stand.

55. **Landmark windows:** which landmarks first, and from what: the aerial photo and v1's art by my eye, or
    the owner's own knowledge of the buildings?

## 23. The cathedral's windows as they are (23 November, $0)

Branch `v2-phase3-landmark-windows`. **Spent: $0.** No pod. The owner's answers of 23 November: the
surfaces-only version "looking good"; merge PR #20 "yes" (merged as c6c1276, CI green); the cathedral's real
windows: "look for images and aerial photos and figure it out". That answers question 55 for the cathedral.

### 23.1 What was wrong, and why

The church rule (section 11) is a layout: one row of windows per wall, sized to the wall. It knows no apse, no
crypt and no clerestory. On the cathedral it drew the apse's windows from near the ground to mid height (they
stand in the upper half, over a crypt), single lancets where the choir has pairs of small lights, tall church
windows on the two-storey blocks beside the apse, windows from the ground on the nave (they stand in the upper
part of each bay), and a pair of belfry openings on a tower face that has one. These are the owner's second
and third faults of 22 November.

### 23.2 The sources, and how they were read

- **v1's aerial capture of the area** (the picture v1 was painted from), flattened onto each wall of the 3D
  model: every wall the map's camera sees becomes a straight-on elevation at 12 pixels a metre, with a ruler.
  Windows were read off it in metres. The capture is blurred; a reading is good to about half a metre. Eaves
  and roof lines in it meet the model's within about 0.3 m, which is how I know the two line up.
- **Eight photographs from Wikimedia Commons**, each named in the data file with its author and licence: two
  drone views from the south-west (CC0), two views of the apse from the south, one of the apse and the
  south-west block, one of the choir and west tower, one of a tower's openings, one aerial view of the towers.
  They say what kind each window is (two lights with a round light in the head; flat-headed windows on the
  low blocks; round-headed tower openings) and show the west side, which the capture does not.
- The east side, the side the map shows, stands on an enclosed garden behind trees: no ground photograph shows
  it. There the capture is the only source of positions, and the west side's photographs the source of kinds.
- 21 photographs were fetched as reduced copies to look at, into a scratch folder outside the repository. None
  is in the repository or in the map. The data holds measurements, not pictures.

### 23.3 What was built

- **Data:** `v2/data/structures/landmark_facades.json`. Per building its sources and a datum; per wall a point
  on its foot, the bearing it looks to, its openings in metres as a visitor sees them, and how it was measured.
- **Code:** `v2/data/scene/landmarks.py` puts each description on the joined wall it names, in place of the
  rule's windows, courses and drawn buttresses (`v2/docs/specs/facades.md`, rules 31 to 35). A wall that is
  not described keeps the rule. Walls are named by where they stand, never by a number in a list.
- **Art:** an opening of a described wall says its own head: pointed, round, or flat under a lintel
  (`v2/layers/art_a.py`). Nothing else is drawn differently.
- **Checks:** F28 (gate): every description is on exactly one wall, every opening lies inside its wall and
  clear of the others, a described wall carries none of the rule's buttresses. F29 reports the counts. F2, F3,
  F16 and F17 pass over a described wall, whose rows and sizes are its sources' and not the rule's.
- **Tests:** 7 new (153 in all, all pass).

| The cathedral | |
|---|---|
| Walls described | 21 (15 from the capture, 5 from photographs, 1 as the mirror of its other side) |
| Openings | 52: 16 two-light windows, 32 single lights, 4 belfry openings; one wall is blank |
| A wall turned round | the west tower's east face over the nave roof: the model had it looking west |
| Windows in the test area | 39,701 (39,688 before) |

| Part | Before | Now |
|---|---|---|
| Apse | a window from 2.6 to 14.6 m on each side | a two-light window from 11.5 to 22.0 m on each side, a flat crypt window at its foot |
| Choir, straight bay | one window a side | two a side |
| Choir, east clerestory | four lancets | four pairs of small lights |
| Nave, east wall | six windows from 2.6 m, with drawn buttresses | six windows from 9.8 to 16.5 m, between the model's own buttresses |
| Towers | a pair of belfry openings and a round window per face | one round-headed belfry opening per face, small round-headed windows under it |
| Blocks beside the apse | tall church windows | small flat-headed windows on two floors |

![The apse: before and now](img/test_landmark_cathedral_1.jpg)
![The nave and towers: before and now](img/test_landmark_cathedral_2.jpg)

### 23.4 The build

`python -m v2.build test g3`, 50.3 minutes of stage time, run alone at low priority. The release is
`549133649c88`; `data/v2/test/release/current.json` points at it (`c46716ca4c9b` is still on disk).

- **57 of 57 stages pass. 277 gate entries pass, 0 fail.** No threshold was changed.
- **The two speed checks of section 22.2 pass again:** C2b 94 frames a second, X8b 93.7, against 60. Nothing
  in the viewer was changed between the two runs. I still do not know why the machine paced frames at about
  22 a second on 22 November.
- F28 passes (0 that do not fit). Lines: building edges 96.3%, window rows 99.8%, church tracery 99.6%,
  against 95%.

### 23.5 The six blocks and the viewer

Inputs, pictures and the viewer's copy were made again on the new release in the surfaces-only way. Even light
24 of 24 (worst 1.0%); window rows 99.8% to 99.9%; building edges 93.8% to 98.0% (the Bock's close up under
95%, as the code art is there); 0 of 24 fail the vehicle detector; one building in two paintings 0.0% apart at
the median. I looked at the cathedral in the viewer at 13:00 after this change: the new windows are there.

### 23.6 Limits, said plainly

- **Kinds are the rule's kinds.** A two-light window is drawn as the rule's two-light window, whatever its real
  tracery. A triple window is three lights side by side.
- **The south-west block's windows are approximate** (two pairs on each floor): trees and a tower hide part of
  that wall in every photograph I found. They are marked `photo` in the data.
- **Not described, because the map's camera does not see them:** the north front on rue Notre-Dame, the west
  side and the west portal. They keep the rule. They will need describing before other viewing angles
  (`PLAN_V2.md` section 10.1).
- **One hidden part left empty:** the south end of the east side block's wall stands behind the round stair
  turret in every source. Its third window is likely there; it is not entered.
- **The copper spire over the crossing is still drawn in slate and stone.** It is green in every photograph.
  Materials are set per building, not per part of one; this needs a small change of its own.
- **The west tower's spire** still shows the tan gable faces of the 3D model at its foot. Not a window fault;
  not touched.
- **The capture's licence** as a source to measure from was not looked into (the same open point as in section
  18 for using it as paint input). The data file holds only measurements read off it.

### 23.7 Open questions

44, 46 and 53 stand.

56. **Other landmarks the same way?** The Grand Ducal Palace and Neumünster Abbey are not churches: the house
    rule lays out their windows, and I have not checked them against photographs. Saint-Michel, Saint-Jean du
    Grund and Sainte-Cunégonde are on the church rule. Each takes about what the cathedral took.
57. **The copper spire in green** (a small code change, $0)?

## 24. The copper spire, and three more churches as they are (23 November, $0)

Branch `v2-phase3-landmarks-2`. **Spent: $0.** No pod. The owner's answers of 23 November to section 23: the
cathedral's windows "looks good"; merge PR #21 "yes" (merged as df67c6d, CI green); the copper spire "do it";
the other landmarks the same way "do it". That answers questions 56 and 57.

### 24.1 The cathedral's central spire, in copper

- The spire over the crossing and its lantern are copper gone green; the two tower spires stay slate, as every
  photograph shows them.
- **How:** a well-known building's entry in `v2/data/structures/landmark_styles.json` may now list `clad`
  parts: an upright cylinder (centre, radius, the altitude it starts at) and a palette colour. What the model
  has of the building inside it, walls and roofs alike, is that one colour (`v2/layers/art_a.py`,
  `v2/layers/render.py`; `v2/docs/specs/layer-05-buildings.md`). The palette has a new colour, `roof_copper`.
- It is a material of its own, so the shadow check compares it with itself, and a painting's colours do not
  reach it: in the surfaces-only pictures the spire stays green.

### 24.2 The other landmarks: what was done, and what was left and why

All five were laid over v1's aerial capture, wall by wall, and four of them looked up on Wikimedia Commons. 25 photographs
were fetched as reduced copies into a scratch folder outside the repository; the ones used are named in
`v2/data/structures/landmark_facades.json` with their authors and licences.

| Building | Result |
|---|---|
| **Saint-Michel** | 4 walls described, 13 openings. The south wall has a row of five round-headed windows under the eave and small windows below, where the rule drew three tall stained windows with buttresses; the wall east of it has small windows as on a house, where the rule drew one two-light window 9 m tall; the tower face has one belfry opening, where the rule drew a pair and a round window. |
| **Saint-Jean du Grund** (the abbey's church) | 2 walls described, 4 openings: each tower face has one round-headed belfry opening and a small square window under it, where the rule drew a pair of openings and two lancets. The wall onto the cloister keeps the rule: the capture shows its four tall windows where the rule put them. |
| **Sainte-Cunégonde** | 7 walls described, 22 openings. The nave has a plain lancet 1.3 m wide in each bay, where the rule drew two-light windows 1.9 m wide; the tower front has a tall lancet, a pair of small lights and a pair of belfry openings over the portal, where the rule drew a rose; the stair turrets have their two floors of small windows, where the rule left them blank. |
| **Grand Ducal Palace** | Not described, from the capture alone (no photograph was fetched: none would show what the camera sees). Its known front looks north-west onto the rue du Marché-aux-Herbes, away from the map's camera. What the camera sees of it is turret faces and short walls 3 to 6 m wide between its neighbours, in shade, where the capture is too soft to read a window; the house rule's stacked windows agree with what little shows. |
| **Neumünster Abbey, the wings** | Not described. The long east wing is seen at a grazing angle; the house rule's three rows agree with what shows. |

So the description of a wall by hand (facades.md rules 31 to 35) still takes a church's joined walls only. A
house-rule wall cannot be described yet. Nothing in the test area needs it for this camera; the palace's front
will need it before other viewing angles (`PLAN_V2.md` section 10.1).

In all, four buildings are now described: 34 walls, 91 openings (the cathedral's 21 and 52 among them).
Windows in the test area: 39,713 (39,701 before).

![Saint-Michel and Sainte-Cunégonde: before and now](img/test_landmark_churches_1.jpg)
![The cathedral's central spire and Saint-Jean du Grund's tower: before and now](img/test_landmark_churches_2.jpg)

### 24.3 The build

`python -m v2.build test g3`, 48.7 minutes of stage time, run alone at low priority. The release is
`1747d34158bd`; `data/v2/test/release/current.json` points at it (`549133649c88` is still on disk).

- **The first run stopped at one check, and the fault was in the check.** F13 (windows clear of doors) read a
  window's whole record as a rectangle. A described window's record also carries its kind and its head, and
  Sainte-Cunégonde's tower front is the first described wall with a door. The check now reads the rectangle
  only (`v2/checks/data_checks.py`). The art was already built; the checks were run again (43 seconds).
- **57 of 57 stages pass. 280 gate entries pass, 0 fail.** No threshold was changed.
- F28 passes (34 of 34 descriptions on a wall, nothing outside its wall or over another). F13 passes.
- No baked light: 0 of 227 materials differ in the photo's shadow (worst 4.0% on buildings, against 5%).
- Lines: building edges 96.3%, window rows 99.8%, church tracery 99.5%, against 95%.
- Speed: C2b 94.2 frames a second, X8b 94.8, against 60.
- Tests: 1 new (154 in all, all pass).

### 24.4 The six blocks and the viewer

Inputs, pictures and the viewer's copy were made again on the new release in the surfaces-only way. Even light
24 of 24 (worst 1.0%); window rows 99.8% to 99.9%; building edges 93.8% to 98.0% (the Bock's close up under
95%, as the code art is there); 0 of 24 fail the vehicle detector. Saint-Michel and the abbey lie inside the
blocks; Sainte-Cunégonde lies east of them and shows as code art. I looked at the cathedral's block as painted:
the spire is green.

### 24.5 Limits, said plainly

- **Saint-Michel's row of five windows is drawn 1.3 m lower than it is.** The model's eave there slopes down to
  the left; the real one is level. An opening must lie inside the model's wall, so the row is set under the
  model's eave. Count and spacing are the capture's.
- **Saint-Michel's wall east of that row is approximate** (four small windows): the capture is soft there and
  another building hides its lower right. No ground photograph found shows the church's south side at all:
  other buildings stand in front of it.
- **The three churches are drawn in bare sandstone, and they are not.** Saint-Michel is rendered in cream with
  stone corners, Saint-Jean in ochre, Sainte-Cunégonde in white with a rubble-stone tower. The kind "place of
  worship" makes every church stone. This is a colour question, not a window one; not touched (question 58).
- **Kinds are the rule's kinds**, as for the cathedral: a small flat-headed window on a church wall is drawn
  with leaded glass like a lancet.
- **Not described, because the map's camera does not see them:** Saint-Michel's east end with its tall window
  and its front, Saint-Jean's river side, Sainte-Cunégonde's north-west side.
- **The cathedral's west tower spire** still shows the tan gable faces of the 3D model. Not touched.
- **The capture's licence** as a source to measure from is still not looked into (section 23.6).

### 24.6 Open questions

44, 46 and 53 stand. 56 and 57 are answered.

58. **The three churches' wall colours** (cream, ochre and white render in place of bare stone; a line each in
    `landmark_styles.json`, and Sainte-Cunégonde's stone tower would need the walls of one church in two
    materials; $0)?

## 25. The three churches' wall colours, and the whole test area's paint job (23 November, $0)

Branch `v2-phase3-church-colours`. **Spent: $0.** No pod. The owner's answers of 23 November to section 24: the
spire and the three churches are "good enough for v2"; merge PR #22 "yes" (merged as 501873a, CI green); the
churches' real wall colours "yes"; the quote for painting the whole test area as the next step "yes". That
answers question 58 and opens question 53.

### 25.1 The wall colours

| Building | Before | Now | From |
|---|---|---|---|
| **Saint-Michel** | bare sandstone | cream render, corner stones | the photographs named in `landmark_facades.json` |
| **Neumünster Abbey with Saint-Jean du Grund** | white render | ochre render, the wings and the church alike | the same |
| **Sainte-Cunégonde** | bare sandstone | white render; the tower stays coursed sandstone | the same |

- **A correction to section 24.5.** It said all three were drawn in bare sandstone. Saint-Jean du Grund was not:
  the abbey's entry already made the whole building white. White was wrong too; the photographs show ochre.
- **How.** A church whose own entry in `v2/data/structures/landmark_styles.json` gives a `facade` colour is
  rendered in it. Two new keys: `stone_parts` (a name and an outline on the ground: the building's walls
  standing in it stay sandstone, here Sainte-Cunégonde's tower) and `quoins` (true or false where the
  photographs show corner stones or none). `v2/layers/art_a.py`; `v2/docs/specs/layer-05-buildings.md`.
- **The colours are palette colours chosen by eye** from the photographs (`facade_cream`, `facade_ochre`,
  `facade_white`), not measured from them.
- **Not done:** Sainte-Cunégonde's buttresses and Saint-Michel's corner stones are stone-coloured in the
  photographs; here the buttresses are the wall's white with their outline, and the corner stones are the pale
  trim colour. Sainte-Cunégonde's tower has lighter corner stones on rubble; here it is plain coursed ashlar.

![The three churches: before and now](img/test_church_colours.jpg)

### 25.2 The build

`python -m v2.build test g3`, 50.9 minutes of stage time, run alone at low priority. The release is
`9de8d10933b1`; `data/v2/test/release/current.json` points at it (`1747d34158bd` is still on disk).

- **57 of 57 stages pass. 280 gate entries pass, 0 fail.** No threshold was changed.
- No baked light: 0 of 227 materials differ in the photo's shadow (worst 4.0% on buildings, against 5%).
- Lines: building edges 96.3%, window rows 99.8%, church tracery 99.5%, against 95%.
- Speed: C2b 93.0 frames a second, X8b 94.7, against 60.
- Tests: 1 new for the colours and 5 for section 25.3 (160 in all, all pass).

### 25.3 The whole test area's paint job: T4

The plan's step 5 (section 18.3): the six blocks' route on the whole test area. Everything but the paintings
is made and was run; the paintings are the paid part.

- **The grid.** Windows of 1024 px at v2's own scale (0.125 m a pixel), stride 768, over every tile with a
  building or a structure: 109 windows. 8 lie outside the area's outline and have nothing to paint; **101 are
  painted**, one painting each. v2's scale and not v1's half scale, because a painting sits closest to the
  model there (section 13.1) and its texture is at the map's pixel. The six blocks' own paintings are not
  reused: they are on another grid.
- **What a painting is given** is what T1's were: v1's aerial capture enlarged to v2's scale, v2's line
  layout, v1's own prompt, v1's style model (`python -m v2.bakeoff inputs area`; 202 files, 158 MB).
- **What is taken from a painting** is the owner's choice of 22 November: each building's colour and the fine
  texture of its plain surfaces. Every window, dormer, line and the light are the model's. A building takes
  one colour over all the windows that show it, and is drawn from the window that shows the most of it.
- **A fault found on the way, in the count.** The first count was 109: where a window reaches outside the
  area nothing is built, and those empty pixels were read as structures. `inputs.render_window` now leaves a
  pixel with nothing on it to no layer. Inside the area nothing changes.

Code: `v2/bakeoff/detail.py` (the grid, the inputs, and `targets`, `seams` and `variant_release` on it),
`jobs.py` (T4), `bundle.py`, `pod/run.sh`, `__main__.py`; 5 new tests.

### 25.4 The dry run, at $0

The whole route on the 101 windows with v1's finished art in the paintings' place
(`python -m v2.bakeoff targets --source area_free --mode surface --viewer`, 8.9 minutes at low priority).
v1's art is coarser than a fresh painting and has the sun in it, so this proves the route, not the look.

| Check | Result |
|---|---|
| Pictures made | 101 of 101 |
| Even light (5% per building) | 0 of 101 fail; the worst 0.9% |
| Window rows (95%) | 101 of 101; the least 98.4% |
| Building edges (95%) | 94 of 101; 7 between 89.9% and 94.5%. Not compared with the code art's own score on those windows; the six blocks' Bock close up was under 95% as code art too |
| One building in two neighbouring windows: difference of brightness (2,737 walls and roofs) | median 0.08%, worst tenth 0.9%, 1.1% of them over 5% |
| Tiles written for the viewer | 289, at every zoom of layers 5 and 6 |

- **Seams between neighbours are now measured on real neighbours.** Section 20.4 had only a forecast.
- **61% of the painted surface was not taken from v1's art** (windows, dormers, faces in two tones); there the
  code art shows in the building's painted colour. On T1's fresh paintings the same figure was 33.5%.
- I looked at one stretch of the old town two windows wide as the tiles have it: no line where two windows
  meet, one colour a building.
- **Not done in the dry run:** the vehicle detector (v1's art is not what will be painted); the build's own
  gates on the painted tiles; the far-zoom tiles (zoomed far out the view is still the code art).

![The dry run: code art, and the same with v1's finished art through the route](img/test_area_dryrun.jpg)

Sheets of the six windows with the most to paint (v1's art as placed, the surface taken, the picture, code
art): `v2/docs/img/test_detail_targets_area_free_1.jpg`, `_2.jpg`.

### 25.5 The quote

| Quote | GPU | Expected | Worst case | Phase 3 after it, worst case |
|---|---|---|---|---|
| q0019 | RunPod A100 SXM, secure, $2.19/h (read 23 Nov) | $1.73 (47 min) | $2.19 (60 min cap) | $2.82 of $8 left |

- **Time plan**, from T1 to T3 on the same machine: 669 s around the painting, 101 paintings at 21 s, 30 s
  for results: 2,820 s. The cap leaves 13 minutes. Paintings come back as they are made and the painter skips
  what exists, so a run cut by the cap keeps what it painted.
- **Why it is above section 18.3's estimate** ($1.60, worst case $2.15): that figure was Phase 2's, at 10 s a
  painting on another GPU. The three trial runs measured 17.7 to 20.9 s.
- Phase 3 has spent $2.99 of $8. No pod of ours is open; `luxembourgish-asr-pilot` not touched.
- **Not approved.** It needs the owner's OK (question 53).

### 25.6 After the paintings, at $0

Pictures, checks and the viewer's copy (`targets --source T4 --cars --viewer`); then what the dry run left out:
the vehicle detector on all 101, the build's own gates on the painted tiles, and the far-zoom tiles.

### 25.7 Limits, said plainly

- The art this makes is not method A. Gate G2 chose A for the whole city (question 44); T4 is the test area
  only and decides nothing for the city.
- The aerial capture's licence for this use is still not looked into.
- The cliffs and the trees stay code art (question 46).
- Windows reach outside the area at its edge: the model paints ground there that is never used.

### 25.8 Open questions

44 and 46 stand. 58 is answered.

53. **Approve q0019** (paint the whole test area: expected $1.73, worst case $2.19)?

## 26. The whole test area, painted (23 November, $1.69)

Branch `v2-phase3-test-area-paint`. The owner's answers of 23 November to section 25: "Approve q0019
(Recommended)" and, for PR #23, "Merge (Recommended)" (merged as 2690bfd, CI green). That answers question 53.

| | |
|---|---|
| Spent | **$1.6946** (quote q0019: expected $1.73, worst case $2.19). Pod `iilx3elqn8dkrw`, A100 SXM, secure cloud, $2.19/h, 46.0 minutes, finished, terminated. |
| Made | 101 of 101 paintings, 20.8 s each |
| Phase 3 | $4.6821 of $8 spent, $3.3179 left, nothing committed |
| Reconciled | By account balance: RunPod's fell by $8.3942 since before the first v2 pod, the ledger has $8.3981. The per-pod billing lines could not be read today. |
| Pods | None of ours left (`python -m v2.bakeoff pods`); `luxembourgish-asr-pilot` not touched |

### 26.1 The paintings, and the pictures made from them

The paintings are v1's look over the whole area. The model also painted things that are not there (two
waterfalls, cars on the roads). None of it is used: a painting gives each building its colour and the texture
of its plain surfaces, nothing else.

`python -m v2.bakeoff targets --source T4 --mode surface --cars --viewer` (10.9 minutes at low priority):

| Check | As painted | As pictures |
|---|---|---|
| Even light (5% per building) | 93 of 101 windows fail | **0 of 101 fail**; the worst 1.1% |
| Window rows (95%) | median 85.4% | **101 of 101**; the least 98.9% |
| Building edges (95%) | median 90.6% | 91 of 101; 10 between 89.9% and 95% (not compared with the code art's own score on those windows) |
| One building in two neighbouring windows: difference of brightness (2,737 walls and roofs) | | median 0.22%, worst tenth 1.1%, 0.84% over 5% |
| Vehicles (the build's detector) on the 101 pictures | | 0 |

- 2,052 walls and roofs take one colour each over all the windows that show them.
- **Two thirds of the painted surface (67.5%) is not the painting's**: where it drew a thing (a window, a
  dormer, a tree in front), the code art shows in the building's painted colour. The painting's own texture
  is on the other third.

### 26.2 Two faults found before the paintings were judged, both in the viewer's copy

- **What a layer holds behind another layer kept the code art's colour.** A picture is of the nearest surface.
  A wall behind a cliff or a bridge is in the buildings' tiles all the same, and it stayed as the code drew
  it: a patch of another colour with a layer switched off, and a difference the build's shadow detector reads
  as light. On the dry run 47 of 189 materials failed for it. Those pixels now take their own material's
  colour change (823,885 pixels here); the dry run went to 2 of 189.
- **The far-zoom tiles were not remade** (section 25.4). They now take the new colour wherever layer 5 or 6 is
  their nearest surface (34 tiles).

Both are in `variant_release` (`v2/bakeoff/detail.py`), each with a test.

### 26.3 The build's own checks, on the painted tiles

`python -m v2.bakeoff gates --source T4` runs the build's check functions on the viewer's copy, with the
build's parameters and thresholds (10.3 minutes).

| Check | Code art (section 25.2) | Painted tiles |
|---|---|---|
| Lines: building edges, window rows, church tracery (95%) | 96.3%, 99.8%, 99.5% | **pass**: 97.4%, 99.8%, 99.5% |
| Church glass, no shutters or shop fronts on churches | pass | **pass** |
| Baked light: materials that differ in the photo's shadow by more than 5% (of 227) | 0; worst 4.0% | **1: fails.** One small roof, 5.2% |
| Shadow direction at 08:00, 13:00, 19:00 | pass | pass (the light is the release's own) |
| Vehicles on every tile of every colour layer (966 tiles; score 0.10) | 0 | **1: fails.** "A bus", score 0.101 |
| v1's seam rule at tile borders, buildings: flagged at borders, and through the tiles' middles as a control (of 740) | 3, 3 | 6, 10 |
| The same, structures (of 55) | 3, 0 | 3, 0 |

- **The roof.** The detector reads every third tile; in the one it read, a strip of this roof 25 px wide lies
  at the tile's edge: 85 pixels in the model's shadow against 139 beside them. Over the whole roof the two
  differ by 0.7%. What it measures there is the painting's texture on a small sample, not a shadow. On the
  four windows I measured, what is left of a cast shadow inside a side is 0.5% at the median, 8% at the most
  (on 50 pixels).
- **The bus.** A storey on a flat roof with a row of windows, the 3D model's own shape. In the code art its
  roof is dark slate and the detector stays under 0.10; in the painted colours the roof is light and it reads
  0.101. No vehicle is painted there.
- **Both stand as failures.** No threshold was changed and nothing was listed as an exception: that is the
  owner's to decide (question 59).
- **Not run on the painted tiles, and why:** the build's seam gate and the independence check compare a tile
  with the code's own render, which a painted tile is not. The viewer's check (speed, layer toggles) reads no
  colour of layers 5 and 6; it was not run again.

### 26.4 In the viewer

`python -m v2.view test_painted --port 5175`. I looked at the whole area zoomed out and at the old town close
up at 17:00: the painted colours are there at both, the light and the shadows move over them, no line where
two windows meet. I did not look at night or at every part of the area.

![The old town: code art, and painted](img/test_area_painted_1.jpg)
![The plateau and Pfaffenthal: code art, and painted](img/test_area_painted_2.jpg)
![The viewer, the whole test area](img/test_area_painted_viewer_far.jpg)
![The viewer, the old town at 17:00](img/test_area_painted_viewer_1700.jpg)
![Sainte-Cunégonde, Saint-Michel, the cathedral, the abbey: code art, and painted](img/test_area_painted_landmarks.jpg)

Sheets of the six windows with the most to paint: `v2/docs/img/test_detail_targets_t4_1.jpg`, `_2.jpg`.

### 26.5 Limits, said plainly

- **The painted area is cream walls and slate roofs, as v1 is.** The code art's house colours (pink, green,
  blue, red tile) are gone: a building's colour is the aerial photo's, through the painting.
- **Section 25.1's church colours do not show in the painted area.** There a church takes its painting's
  colour: Sainte-Cunégonde's nave is cream, not white. Its tower stays stone and the cathedral's spire stays
  copper green.
- **Texture is on a third of the surface** (section 26.1).
- Even light and one colour pass because levelling makes them pass; what the eye sees inside a side is not
  in those numbers. The build's shadow detector is the independent measure, and it finds one roof.
- The aerial capture's licence for this use is still not looked into. The cliffs and the trees stay code art.
- This is the test area. It decides nothing for the city: gate G2 chose method A (question 44).

### 26.6 What the city would cost this way (an estimate, not a quote)

The commune is about 33 times the test area: about 3,300 windows. At 21 s a painting on the same machine that
is about 19 hours, about $43 at today's price, in runs of a few hours each. Phase 4's line is $60. The 10%
pilot the plan asks for first would be about $4.50.

### 26.7 Open questions

44 and 46 stand. 53 is answered.

59. **The two narrow failures on the painted tiles** (one roof at 5.2% against 5%; one rooftop storey read as
    a bus at 0.101 against 0.10): list each as an exception with its reason, or have me look for a cause to
    fix in the method first?
60. **Which art for the city** (gate G2, question 44): the code art, or painted this way?

## 27. The two narrow failures fixed, and the painted area closer to v1's colour (23 November, $0)

Branch `v2-phase3-paint-gates`. **Spent: $0.** No pod. The owner's answers of 23 November to section 26: the
painted area "looks good"; merge PR #24 "do it" (merged as 31fe13e, CI green); the two narrow failures "fix
them"; which art for the city "show pictures side by side". Then, on seeing them: "the colors in v1 are more
alive, can we do something about it?"

### 27.1 The roof that failed the shadow detector

- **The cause.** The painting kept a shadow as a band about 5 px wide along that roof's foot. The texture is
  the painting's brightness against its local mean over 7 px, so a shadow wider than that falls out and one
  narrower does not. On the exact strip the detector read, the picture was 5.5% darker in the model's shadow
  than beside it; the painting itself is 4.2% darker there; with no painted texture the picture is 0.8%, as
  the code art is.
- **The fix.** The 3D model's shadow for the aerial photo's sun is known. The local mean is now taken on each
  side of that shadow line apart (`transfer`, `cast`; `v2/bakeoff/detail.py`). The strip: 0.9%.
- **Tried and taken out again:** levelling the shadow's pixels to the lit ones per building part (it moved
  nothing: the residue is local, not over the whole shadow), and bringing the kept texture to a mean of
  nothing per face (no effect on the strip, and none in a test made for it).
- **The build's shadow detector on the painted tiles: 0 of 227, the worst 4.3%** (it was 1 at 5.2%; the code
  art is 0, worst 4.0%).

### 27.2 The colour, against v1

Measured on the old town, the same ground in each (brightness and saturation from 0 to 1):

| | Buildings, brightness | Buildings, saturation a pixel | Darkest and lightest twentieth |
|---|---|---|---|
| v1's finished art | 0.47 | 0.25 | 0.13 to 0.85 |
| T4's painting, as painted | 0.44 | 0.27 | 0.10 to 0.86 |
| v2 painted in the viewer, before | 0.53 | 0.17 | 0.18 to 0.82 |
| v2 painted in the viewer, now | **0.46** | 0.20 | 0.18 to 0.75 |

- **The model paints as vividly as v1.** The colour was lost in making the picture.
- **The cause found: each part's colour was read at its highlights.** The upper band of a part's brightness
  (walls 70% to 95%) was taken as "the lit side". It read walls 38% brighter than the painting has them and
  roofs light grey for dark slate.
- **The fix.** A part's colour is read where the 3D model says the sun falls, over the middle of those pixels'
  brightness (walls 50% to 85%, roofs 30% to 70%): the tone the surface has. A part with too few pixels in the
  light is read as before (`part_colour`, `SURFACE`). No building came out dark on the window tried; a first
  try (the most common tone of all pixels) turned three walls black and was dropped.
- **What it does not close.** Averaged over an area the painted colours are as saturated as v1's (walls 0.27
  against 0.22). What v1 has more of is difference from pixel to pixel and a wider run from dark to light:
  ink, shading inside a face, deep street shadows. The darkest tone in v2 is its ink line (0.18).
- **Not the light.** The viewer's daylight already tints the shade blue and has about v1's contrast between
  lit and shaded faces (the painting: walls 144 lit against 122 in the model's shadow, roofs 114 against 82).
  It was not changed.

![v1's art, v2 painted before, v2 painted now: the old town at the photo's hour](img/test_area_painted_against_v1.jpg)
![One window: the painting, the picture before, the picture now (no light)](img/test_area_painted_colour_reading.jpg)

### 27.3 The whole area made again, and its checks

| Check | Section 26 | Now |
|---|---|---|
| Pictures: even light (5% per building) | 0 of 101 fail, worst 1.1% | 0 of 101 fail, worst 1.4% |
| Pictures: window rows (95%) | least 98.9% | least 96.3% |
| Pictures: building edges (95%) | 91 of 101 | 86 of 101; the least 79.9%, the median 96.7% |
| Pictures: one building in two neighbouring windows, median | 0.22% | 0.17%; 0.84% over 5% |
| Pictures: vehicles (the build's detector on each picture) | 0 of 101 | **3 of 101**, see below |
| Build: lines (edges, window rows, tracery; 95%) | 97.4%, 99.8%, 99.5% | **pass**: 96.5%, 99.8%, 99.5% |
| Build: baked light (of 227) | 1 fails, 5.2% | **pass**: 0, worst 4.3% |
| Build: vehicles on every tile of every colour layer | 1 fails, 0.101 | **pass**: 0 |

- **The rooftop storey read as a bus is gone.** Its roof had been read too pale; at its own tone the detector
  stays under 0.10. This is the same cause as section 27.2, not a change made for the detector.
- **The three pictures the detector marks are not the gate**, and none is a vehicle: a strip of wall at one
  picture's edge (0.106), and one small building in two pictures (0.124, 0.136). That building is a dark blue
  shelter beside the railway; the aerial photo shows it dark blue, the code art drew it pink, and at its own
  colour, whole in a picture with the road beside it, it reads as a bus. On the tiles, where the gate reads
  each layer by itself, the detector finds nothing.
- **Edges on dark roofs.** With roofs at their own tone the ink line stands out less from them, and the line
  score falls on some pictures. The build's score over the whole area passes (96.5% against 95%; the code art
  96.3%).
- Tests: 2 new (164 in all, all pass).

### 27.4 The side-by-side pictures

Eight views of the test area photographed in the viewer, code art beside painted, and the old town against
v1's art, on one private page for the owner (not in the repository). The viewers: painted
`python -m v2.view test_painted --port 5175`, code art `python -m v2.view test --port 5176`.

### 27.5 Limits, said plainly

- v1 still has the wider run from dark to light (section 27.2). Closing it means either deeper darks in the
  ink and the windows, more of the painting's own shading inside a face (against the even-light rule), or a
  change to the look's grade. None was tried.
- The ground, the cliffs and the trees are the code art's in both; in v1's art they are darker and greener.
- The pictures against v1 are not framed to the pixel alike.
- I looked at the old town and at the eight views; not at every part of the area at the new colours.

### 27.6 Open questions

44 and 46 stand. 59 is answered (both fixed by a cause; nothing listed as an exception).

60. **Which art for the city** (gate G2): the code art, or painted this way?
61. **More of v1's contrast** (deeper darks, a wider run from dark to light): try it, or is the painted area
    alive enough now?

## 28. v1's ground: step 1 of three (23 November, $0)

Branch `v2-phase3-ground`. **Spent: $0.** No pod. Shown the painted area against v1's art, the owner said on 23
November: "in the v1 I like the texture of the ground, asphalt and also the trees". Asked where to start, the
owner chose "Ground, then asphalt, then trees (Recommended)", each step shown before the next, and "Merge
(Recommended)" for PR #25 (merged as acaaeea, CI green).

### 28.1 What was tried first, and did not work

Lifting the ground, the roads and the trees out of the 101 paintings, as the buildings' surfaces are (two
windows, in a scratch tool, nothing kept):

- **Texture alone hardly shows.** The ground stays pale.
- **Colour too goes wrong where the painting and the map disagree.** One meadow came out teal: the model had
  painted water there (and a waterfall beside it).
- **Trees came out flat lime green.**

What it showed is that three different things make v1's ground and trees, and one of them is texture:
what the ground is, its tone, and how it is drawn.

### 28.2 What the ground is: lawns and gardens where OSM is silent

- **The fault.** Land OSM does not class was drawn as paving inside the built-up area: 21% of the ground seen.
  Gardens and planted slopes were bare beige.
- **The rule** (`v2/data/scene/groundcover.py`, a new scene part; `v2/docs/specs/scene.md` "Ground cover";
  layer-01 rule 1). The orthophoto classes the land on a 0.5 m grid and is never a colour, as layer 1's own
  spec allowed for from the start. A cell is vegetated where the green share of the readable land within about
  5 m is 35% or more; land under buildings, within 1.5 m of a surveyed crown or in deep shadow is not read and
  takes its surroundings' answer. So a street tree does not turn its pavement into lawn, and a lawn keeps its
  dry patches.
- **The thresholds were set on the land OSM does class**, and three new data checks measure the same on every
  build: GC1 the photo covers the area (100%); GC2 of OSM's squares, car parks and rail ground, 5.3% come out
  vegetated (limit 15%); GC3 of OSM's gardens, 79.9% (limit 70%).
- **A quarter of the unclassed land (25.6%) becomes lawn.**
- **Limit: the photo is of a dry summer.** A straw-coloured lawn is not told from paving and stays paved: of
  OSM's own lawns only 40% come out vegetated. A second photo from another season would be a new download;
  not asked for.
- **Limit: the photo on disk covers v1's extent**, not the whole commune. GC1 would fail where it does not.

### 28.3 Its tone and its drawing

Measured class by class, in the model's light and with no tree in front, on v1's art and on the T4 paintings,
which agree with each other:

| Class | v1 against v2's palette | Now |
|---|---|---|
| Paving, squares | 0.67 to 0.72 of its brightness, warmer | set to v1's tone |
| Grass, pitch | 0.82 to 0.83, more olive | set between v2's green and v1's |
| Meadow, garden, wood, scrub | 0.58 to 0.89 | darkened |
| Roads | 0.95 to 1.05, warmer | not changed (step 2) |

- The palette's ground colours, and the pedestrian, path and steps colours that lie in the same plane, were
  changed (`v2/config/palette.json`, each with its source).
- Paving flags are 2.2 m by 1.1 m (they were 1.5 by 0.75) and square setts 1.4 m, as v1 drew paving; lawns keep
  their patches and lose half their flecks (`v2/layers/detail.py`).
- **Chosen by measurement, then by eye.** The measured tone of unclassed "paving" was olive, because much of it
  was vegetation; I set paving from the squares' tone instead.

![Code art, before and now: Clausen, Grund, the old town](img/test_ground_before_now.jpg)
![Close up: v1's art, the T4 painting, v2's code art before this step](img/test_ground_v1_closeups.jpg)

### 28.4 The builds

| | Ground cover | Ground cover and tones |
|---|---|---|
| Release | `6a8e21900358` | `66735929c193` (current) |
| Stages | 59 of 59 (two new) | 59 of 59 |
| Stage time, alone at low priority | 53.4 min | 49.7 min |
| Gate entries | pass, 0 fail | 283 pass, 0 fail |

- No threshold was changed. No shading on the ground: 0.8% between north and south slopes (limit 2%). No baked
  light: 0 of 227, worst 4.0% on buildings, 1.8% on the ground.
- Lines and speed as before: edges 96.3%, window rows 99.8%; 90 and 94 frames a second.
- Tests: 4 new (168 in all, all pass).

**The painted area on the new ground** (`targets --source T4`, `gates --source T4`): 101 pictures, even light 0
fail; the build's line, shadow and vehicle checks pass (edges 96.5%, 0 of 227 at worst 4.3%, 0 vehicles); the
detector on each whole picture now marks none of the 101 (it marked 3 in section 27.3).

### 28.5 Not done

- Asphalt (step 2) and trees (step 3). The close ups show the trees are the largest difference left: v1's are
  bushy clumps with bright tops, dark undersides and heavy outlines, with no trunk showing; v2's are tall ovals
  on trunks.
- The dry lawns (section 28.2).
- I looked at three views before and after; not at every part of the area.

### 28.6 Open questions

44, 46, 60 and 61 stand.

62. **Is the ground right now**, and shall I go on to the asphalt?

## 29. v1's asphalt: step 2 of three (23 November, $0)

Branch `v2-phase3-asphalt`. **Spent: $0.** No pod. Shown the ground (section 28), the owner answered on 23
November: "1- looks good 2- do it 3- go ahead". PR #26 was merged (d8debab); this is the asphalt.

### 29.1 What v1's roads have that v2's did not

Measured on v1's art at v2's road surfaces, by road style, with no tree in front and out of the model's shadow
(51 of the 101 windows), and looked at close up:

- **The colour is the same.** v1's clean, lit asphalt on main roads is [132, 128, 130] at its most common tone;
  the palette's `road` is [132, 130, 128]. Section 28.3 called v1's roads "warmer": that figure pooled paths,
  pavements and shadows with the asphalt, and was wrong for the asphalt itself. The colour was not changed.
- **The grain.** v2 gave asphalt a grain from pixel to pixel (6%). v1's is smooth from pixel to pixel (1.4% of its
  luminance) and its tone drifts over a few metres (7%, a part of which is markings and lane patches).
- **The markings.** v1's lane lines are bold; v2's were one pixel wide.
- **The edge.** v1's roads have a pale edge (kerb and pavement) inside a dark outline; v2's had the outline only.
- **Crossings.** v1 has zebra crossings (painted from the photo); v2 had none.

![Close up: v1's roads, and v2's code art before this step](img/test_asphalt_v1_closeups.jpg)

### 29.2 What changed

| | Before | Now |
|---|---|---|
| Asphalt surface | pixel grain, 6% | a soft wash: 3.5% over 3 m and 8% over 11 m, no grain (`detail.asphalt`); on decks too |
| Lane dashes | 0.15 m (1 px) | 0.25 m (2 px) |
| Kerb | none | 0.3 m of `transport.kerb` outside the carriageway of every street; not on OSM service roads and tracks |
| Crossings | none | bars of 0.5 m every metre where OSM says the crossing is marked, on the carriageway only |
| Road colour | [132, 130, 128] | the same |

- **Crossings come from the data.** A new field of the transport graph, `crossing`, from OSM's `crossing:markings`
  and `crossing` tags (`transport-graph.md`, "Marked crossings"). In the test area 96 edges are crossing ways: 22
  are marked, 3 are unmarked, **71 carry no word either way and get no stripes**. Nearly all of those 71 are
  probably zebra crossings in fact; I left them unstriped rather than draw a marking the data does not give.
- **The carriageway keeps the width the graph gives it**: the kerb is outside it.
- **A new gate, L4.7**: every marked crossing with 2 m or more on a carriageway is striped there. 9 crossings in
  the area qualify (the other marked edges are outside the area or shorter), 0 fail; 39.7% of their 37.8 m is
  striped (bars and gaps are equal; the rest is where a bar meets a kerb or a lane line's gap).

![Code art, unlit, before and now: Kirchberg, above the René Konen tunnel, the boulevard](img/test_asphalt_before_now.jpg)

### 29.3 The build and the painted area

| | |
|---|---|
| Release | `21b51c727efe` (current) |
| Stages | 59 of 59 |
| Gate entries | 284 pass, 0 fail (283 and the new L4.7) |

- No threshold was changed. No baked light: 0 of 227, worst 4.0% on buildings, 2.9% on the transport layer, 1.8%
  on the ground. Vehicle detector on the ground and transport tiles: 0. Centre lines inside their surface: 100%.
  Lines: edges 96.3%, window rows 99.8%. 92 and 95 frames a second.
- Tests: 4 new (172 in all, all pass).

**The painted area on the new roads** (`inputs area`, `targets --source T4`, `gates --source T4`): 101 pictures,
even light 0 fail; the build's line, shadow and vehicle checks pass on the painted tiles (edges 96.5%, window rows
99.8%, 0 of 227 at worst 4.3%, 0 vehicles on buildings and structures); seams between neighbouring windows median
0.17%.

**One figure got worse.** The detector run on each whole picture (not a gate: section 26) marks 2 of the 101 as
"a bus", at 0.115 and 0.107 against the 0.10 line; it marked none in section 28. I looked at both: one is a row
of facades at a picture's top edge beside a kerbed street, the other a red and white shop front. Neither is a
vehicle, and neither is on a road. My reading, not tested: a street that reads more clearly as a street raises
the detector's score for whatever stands beside it.

### 29.4 Not done

- Trees (step 3).
- The 71 crossings OSM says nothing about.
- v1's stop lines, edge lines and arrows: OSM does not carry them.
- The tram's track bed. v1 paints it pale ([224, 203, 181], concrete); v2's is a grey between road and paving. Not
  asphalt, so not touched in this step.
- I looked at four views before and after, not at every road.

### 29.5 Open questions

44, 46, 60 and 61 stand. 62 is answered (the ground looks good).

63. **Are the roads right now**, and shall I go on to the trees?
64. **The 71 crossings without a word in OSM**: leave them unstriped (as now), or stripe every mapped crossing
    that OSM does not call unmarked?

## 30. The crossings, fixed (24 November, $0)

Branch `v2-phase3-crossings`. **Spent: $0.** No pod. Shown the asphalt (section 29) and asked about the 71
crossings OSM says nothing about, the owner answered on 23 November: "1- good enough 2- we have to fix crossings
3- do it 4- go ahead". PR #27 was merged (13b9165).

### 30.1 The rule, and what it rests on

**A mapped crossing is striped unless OSM says it is unmarked** (`crossing:markings` = no, or `crossing` =
unmarked, no or informal). Before, only a crossing OSM called marked was striped.

Two things I tried to decide the undescribed ones better than by a blanket rule:

| | Result |
|---|---|
| The road crossed, on the 1,147 crossing ways of the fetch | Of those OSM describes: over a primary, secondary or tertiary road 288 of 290 are marked (99%); over a residential street 334 of 418 (80%) |
| The 2023 orthophoto: how much brighter the crossing is than the asphalt 4.5 to 6 m to either side (591 crossings read) | Marked ones 24% brighter at the median, unmarked 4%, **undescribed 24%**: as a group they look like the marked ones. One by one the photo is right for 81% on minor roads against 77% for "always marked": not enough to decide each one, so it is not used |

So the rule is right for nearly every undescribed crossing on a main road, and wrong for about one in five on a
residential street (stripes where there are none). That is the stated limit.

### 30.2 The build

| | |
|---|---|
| Release | `cce0dd0cb290` (current) |
| Stages | 59 of 59 |
| Gate entries | 284 pass, 0 fail |
| Crossing edges striped | 93 of 96 (22 before); 3 are unmarked in OSM |
| L4.7 | 41 crossings with 2 m or more on a carriageway in the area, 0 unstriped; 45.3% of their 162 m striped |

- No threshold was changed. Vehicle detector on the ground and transport tiles: 0. No baked light: 0 of 227,
  worst 4.0%. 94 and 96 frames a second. 172 tests pass.
- **The painted area was not remade** for this change: it has the same road layer, and its own checks read
  buildings and structures only. It is remade with the trees (step 3); until then the painted viewer shows the
  roads of section 29.

![Code art, unlit, before and now: above the René Konen tunnel, the boulevard](img/test_crossings_before_now.jpg)

### 30.3 Open questions

44, 46, 60 and 61 stand. 63 is answered (the roads are good enough). 64 is answered (this section).

## 31. v1's trees: step 3 of three (24 November, $0)

Branch `v2-phase3-trees`, on top of `v2-phase3-crossings` (PR #28, open). **Spent: $0.** No pod. The owner's
"4- go ahead" of 23 November (section 30) asked for this step.

### 31.1 What v1's trees have that v2's did not

Measured on v1's art and on v2's tree layer, lit as the viewer lights it at 11:00 on 15 June (the hour of v1's
aerial photo), at three places (the park by the boulevard, the Bock, Rue Vauban; 0.9 million tree pixels):

| | Brightness of 255: 5th, 50th, 95th percentile | Darkest 5%, lightest 5% (mean colour) |
|---|---|---|
| v1's foliage (foliage only, as measured for `layer-07-trees.md`) | about 18 and 150 (5th, 95th) | [10,23,17], [156,176,43] |
| v2 before (`cce0dd0cb290`) | 35, 88, 126 | [29,33,23], [125,150,71] |
| v2 now (`1be22d28fd55`) | 14, 70, 158 | [9,13,8], [163,189,52] |

v1 paints foliage as dark masses with bright yellow-green leaf highlights and heavy dark lines. v2 drew each
crown as a few smooth, pale domes with a fine scale pattern: half of v1's range from dark to light, and a
greyer green.

### 31.2 What changed

| | Before | Now |
|---|---|---|
| A broadleaf crown of 1.2 m radius or more | A few large lobes | A dark core (0.8 of the crown) covered in 8 to 120 leaf clumps on the measured crown's surface, the top one at the measured top |
| A clump | – | A spheroid of 0.6 to 2.4 m radius (0.6 of the crown's radius at most), light on top, dark underneath, its tone ±11% of the tree's |
| Lines | Fine, 0.32 and 0.5 | Heavy and dark green: 0.8 between the clumps of one crown, 0.9 around the crown |
| Lit greens (palette) | [150,178,84], warm [176,186,76], cool [112,166,96] | [130,155,44], warm [150,163,40], cool [100,150,54]; the dark [28,44,24] is unchanged |
| Small crowns and conifers | – | Shape unchanged; they take the new lines and the dark underside |

- **Kept from the data:** every tree's place, measured height, crown width and trunk. A clump never reaches
  outside the measured crown (unit test; TE6 and TE7 pass).
- **No light is baked in.** The bright side of a clump is the viewer's sun on the clump's own normal, so it
  moves with the hour. The dark underside and core follow "up", never the sun, and are a fixed colour. The
  check that reads the tree layer for baked light (L5.1/L9.2) passes: 0 of 229, worst 4.0%.
- Two trials that only repainted the old lobes' surface (a cracked mosaic, then dark dots) were dropped: the
  crown still read as a smooth dome. The clumps are real shapes with their own depth and normals.

### 31.3 The build and the painted area

| | |
|---|---|
| Release | `1be22d28fd55` (current) |
| Stages | 59 of 59 |
| Gate entries | 284 pass, 0 fail |
| Tree layer | 106.4 MB (96.8 before); the release 17.75 MB (17.63) |
| Speed | 120 frames a second over the whole area, 95 at zoom 1 |
| Painted area (`1be22d28fd55_t4_0`) | 101 pictures, even light fails on 0; edges 96.5%, window rows 99.8%; no baked light 0 of 229, worst 4.3%; vehicle gates 0 |

- No threshold was changed. 173 tests pass. Tree checks TE1 to TE7, S-trees (seams: 0.0), D-trees (vehicle
  detector: 0), V1-trees and V5 (season) pass.
- The painted area is remade on this release, so it now has the striped crossings of section 30 as well.
- The per-picture vehicle detector (not a gate) still marks the same 2 of 101 paintings as in section 29
  (highest score 0.15): a row of house fronts and a shop front, not vehicles.

![v1's trees, close up: the park by the boulevard, the Bock, Rue Vauban](img/test_trees_v1_closeups.jpg)

![Before and now at 13:00: the park and Rue Vauban in code art, the Bock painted](img/test_trees_before_now.jpg)

### 31.4 Not done

- **A wood is still many round trees.** v1 paints a wood as one mass of foliage; v2 draws every surveyed tree
  as its own crown, so from close up the clumps read as bunches of balls. Zoomed out the woods read much closer to v1's.
- The clumps are all much the same size within a crown. No branches show, and no gaps to the sky.
- The trunks, the autumn, winter and blossom colours and the conifers' shape were not touched. Only the summer
  greens were measured against v1.
- Looked at: the eight views of both viewers at 13:00, evening and night, and three close views. Not looked at:
  other seasons, and the far north and south of the test area.

### 31.5 Open questions

44, 46, 60 and 61 stand.

| # | Question |
|---|---|
| 65 | Are the trees right? If the clumps read as too round or too regular, the next thing to try is clumps of more varied size and a ragged outline. |

## 32. The trees, second round: closer to v1, and 70% as tall (24 November, $0)

Shown section 31's trees, the owner said they were better, could be more like v1's, and were too big beside the
buildings. Both are done, built and checked. No money was spent; Phase 3 stands at $4.68 of $8.

### 32.1 Too big: what was measured, and what was decided

The trees were drawn at the height the 2024 LiDAR tree survey gives. Those heights were checked against the
LiDAR surface itself (surface less terrain at each tree): they agree to 1.67 m at the median. The trees of the
test area really are tall:

| | 5th | 25th | 50th | 75th | 95th percentile |
|---|---|---|---|---|---|
| Trees, measured height (12,414) | 4.8 | 10.1 | 16.8 | 22.6 | 29.0 m |
| Buildings, ridge height | 3.7 | 10.9 | 13.4 | 17.2 | 24.3 m |
| Trees, as drawn now | 3.3 | 7.1 | 11.8 | 15.8 | 20.3 m |

64% of the trees are measured taller than the median building. So "smaller" could only mean drawn smaller than
measured, which is the owner's call. Three sizes were shown beside v1 as trial drawings: as measured, 80% of
height and width, and 70% of height with the width kept. **The owner chose 70% of height, width kept
(24 November).**

- `trees.drawn_height_scale` = 0.7 in `params.json`. Every tree is drawn at 70% of its measured height. Its
  place and its crown width are unchanged, so the woods stay closed.
- The measured height is kept in the data (`height_measured`) and still decides which trees are kept and the
  crown's shape by age. The shadows come from the trees as drawn, so they are shorter too.
- New gate **TE9**: trees not drawn at 0.7 of their measured height, within 1 cm: 0 of 12,414.
- 40% of the trees are still drawn taller than the median building (64% before).
- This is a departure from the measurement, recorded in `DECISIONS.md` and in `layer-07-trees.md`.

Tried and not applied: narrowing each crown to the LiDAR canopy around it. It would narrow 2,754 trees (7.1 to
4.1 m at the median) and made the trees thinner and taller-looking, the opposite of what was asked.

### 32.2 Closer to v1: what changed in the drawing

| | Section 31 | Now |
|---|---|---|
| A leaf clump | One spheroid | A cluster of five leaf tufts inside the clump's shape: one facing out, four around it, so the outline is lobed |
| A tuft's colour | Smooth from light to dark | Three flat tones: light on top, a mid green on the side, dark underneath, as v1's foliage is drawn |
| Depth inside a crown | – | A tuft that sees less sky (low on the crown, or on the underside of its clump) is darker |
| Lines | 0.8 between clumps, 0.9 around each crown | 0.15 between the tufts of a clump, 0.75 between clumps, 0.9 around the foliage as a whole |
| Between two neighbouring trees | The heavy outline | The same line as between two clumps of one tree, so a wood reads as one mass of leaves |

- **No light is baked in.** The tones and the darkening by sky follow "up" and the tuft's place on the crown,
  never the sun; the sunlit side still comes from the viewer's sun on each tuft's own normal. L5.1/L9.2 passes:
  0 of 255 compared.
- Three earlier trials (smaller tufts, smooth shading) read duller and finer than v1 and were dropped.
- Lit as the viewer lights them at 11:00 on 15 June, at the same three places as section 31: brightness
  13, 71, 165 (5th, 50th, 95th percentile of 255) against 14, 70, 158 in section 31; the lightest 5% is
  [170,199,56]. The trees cover 20% fewer pixels there (0.72 million against 0.90).

### 32.3 The build and the painted area

| | |
|---|---|
| Release | `8e04abbcca4d` (current) |
| Stages | 59 of 59 |
| Gate entries | 285 pass, 0 fail (284 and the new TE9) |
| Tree layer | 99.7 MB (106.4 in section 31); the release 17.54 MB (17.75) |
| Speed | 120 frames a second over the whole area, 94 at zoom 1 |
| Painted area (`8e04abbcca4d_t4_0`) | 101 pictures, even light fails on 0; edges 96.5%, window rows 99.8%; no baked light 0 of 255, worst 4.0%; vehicle gates 0 |

- No threshold was changed. 174 tests pass. Tree checks TE1 to TE9, S-trees (seams: 0.0), D-trees (vehicle
  detector: 0) pass. TE8 (report): drawn height over crown width 1.53 at the median.
- The per-picture vehicle detector (not a gate) marks the same 2 of 101 paintings as before (highest score
  0.15): house fronts and a shop front.

![Section 31's trees and now, at 13:00: the park and Rue Vauban in code art, the Bock painted](img/test_trees_round2.jpg)

### 32.4 Not done

- Every surveyed tree is still its own crown. A wood now reads as one mass because no heavy line parts its
  trees, but it is not painted as one shape the way v1's is.
- The crown widths are as before: the drawn canopy still covers 8.7 ha of open ground and leaves 28% of the
  LiDAR canopy bare (42.0 ha drawn against 46.1 ha measured).
- With the width kept and the height at 70%, tall narrow trees are squatter than they are.
- The trunks, the conifers' shape and the autumn, winter and blossom colours were not touched or looked at.
- Looked at: the eight views of both viewers at 13:00, evening and night, and three close views.

### 32.5 Open questions

44, 46, 60 and 61 stand. 65 stands, on these trees:

| # | Question |
|---|---|
| 65 | Are the trees right now, in drawing and in size? |

## 33. The trees by species (24 and 25 November, $0)

Shown section 32's trees, the owner said they were not that good and asked whether the trees that grow in
Luxembourg could be researched and modelled. They are: built and checked. No money was spent; Phase 3 stands at
$4.68 of $8.

### 33.1 What grows in the city, and what data says so

| Source | What it has | Licence | Used |
|---|---|---|---|
| ACT LiDAR 2024 tree survey (the trees we draw) | Place, height, crown; green broadleaf, red-leaved, conifer or other. No species | CC0 | Yes, as before |
| The city's tree register (Ville de Luxembourg, Service Parcs) | 23,940 trees: Latin name, cultivar, height, crown, street or park | None stated | Yes, by the owner's decision of 25 Nov |
| OpenStreetMap | 88 trees with a species or genus in the commune | ODbL | Yes |
| Remarkable trees (ANF) | 238 trees nationally, about 14 in the commune | CC0 | No (too few; OSM has most) |

The register's count by genus: Acer 16.5%, Tilia 10.8%, Quercus 8.6%, Fraxinus 6.4%, Platanus 5.6%, Carpinus
4.5%, Aesculus 4.2%, Ulmus 4.2%, Prunus 3.6%, Pinus 3.2%, Fagus 3.0%, Betula 3.0%; 102 genera in all.

### 33.2 The 23 species

Each has its own outline, bare trunk, width, leaf texture, greens and bark (`v2/config/tree_species.json`,
`layer-07-trees.md` "Species"): maple, columnar maple, lime, oak, columnar oak, ash, plane, hornbeam, columnar
hornbeam, horse chestnut, elm, cherry, purple cherry plum, beech, copper beech, birch, robinia, Lombardy poplar,
weeping willow, ginkgo, pine, spruce, yew.

- Ten outlines: round, egg, flame, column, spire, cone, pyramid, dome, vase, weeping. A conifer is no longer
  three stacked tiers: a spruce is a cone of tufts, a pine a crown on a bare red-brown trunk, a yew a dark dome.
- Crown widths are the species' (the register's mean height and crown width by genus): a maple 0.50 to 0.58 of its
  measured height, an oak up to 0.64, a columnar oak 0.31, a spruce 0.33.
- The drawing of a crown (clumps of five tufts in flat tones) is section 32's; a round maple's tufts are the same
  shapes as before.
- A species not among the 23 is drawn as the nearest one (an alder as a hornbeam, a pear as a columnar hornbeam,
  a cedar as a pine): 23,749 of the register's 23,940 trees map to one.

![The 23 species, each at three ages beside a 10 m pole, at 70% of their height](img/test_trees_species_sheet.jpg)

### 33.3 Which tree is which species

The first rule that applies decides (`scene.md`, "Tree species"). In the test area (12,414 trees):

| Rule | Trees | Known or by rule |
|---|---|---|
| The city's register, within 4 m | 736 | Known |
| OpenStreetMap species, within 3 m | 4 | Known |
| A street or square whose trees are known | 66 | Known |
| The survey's type (conifer: pine, spruce or yew; red: copper beech or cherry plum) | 666 | By rule |
| By the water | 632 | By rule |
| A street's own species | 732 | By rule |
| Woods and dense stands, in patches | 7,081 | By rule |
| Parks and gardens, in groups | 2,497 | By rule |

- **6.5% of the trees have a known species; 93.5% are plausible, not true tree by tree.** The register covers
  the trees the city looks after, on streets and in parks. The wooded slopes and private gardens that fill most
  of the test area are not in it. (Before the download I told the owner the register would name about four
  trees in ten in the centre; that was wrong.)
- Of the register's 1,062 trees in the area, 736 name a surveyed tree. 267 have no surveyed tree within 4 m,
  about 100 of them under 5 m tall: the LiDAR survey missed them. They are not drawn.
- 43 trees changed type because the register knows better (a pine the survey called a broadleaf, and the like).
- The wood mix (sycamore and ash first, then oak, hornbeam, beech) rests on the city's forest service points in
  the centre; the reading of their codes is ours, not the city's.

### 33.4 The build and the painted area

| | |
|---|---|
| Release | `9ebcda41bae8` (current) |
| Stages | 60 of 60 (the register's download is the new one) |
| Gate entries | 286 pass, 0 fail (285 and the new TE10) |
| Tree layer | 103.4 MB (99.7 in section 32); the release 17.66 MB (17.54) |
| Speed | 120 frames a second over the whole area, 94 at zoom 1 |
| Painted area (`9ebcda41bae8_t4_0`) | 101 pictures, even light fails on 0; edges 96.5%, window rows 99.8%; no baked light 0 of 252, worst 4.0%; vehicle gates 0 |

- No threshold was changed. 181 tests pass (6 new on the species rules, 1 on the species' shapes). Tree checks
  TE1 to TE10, S-trees (seams: 0.0), D-trees (vehicle detector: 0) pass; no baked light in the code art: 0 of 252,
  worst 3.2%.
- New: TE10 (gate) no tree drawn as a species of another kind than its type; TE11 and TE12 (reports) the trees by
  rule and by species.
- The per-picture vehicle detector (not a gate) marks the same 2 of 101 paintings as before (highest score 0.15).

![Section 32's trees and the trees by species, at 13:00: the park and Rue Vauban in code art, the Bock painted](img/test_trees_species.jpg)

### 33.5 Not done

- **Autumn colour and blossom by species.** The viewer still tints every tree alike by season; a horse
  chestnut's candles, a cherry's blossom and a ginkgo's yellow are not drawn.
- The weeping willow's hanging branches barely read.
- The register's trees that the survey missed are not added.
- The register states no licence. If the city objects, its rule is removed and those trees fall back to the
  other rules (`DECISIONS.md`).
- Only the test area is built. The register covers the whole commune and is already downloaded for it.
- Looked at: the species sheet, four places as trials, and from the build the eight views of both viewers at
  13:00, evening and night, and four close views. Not looked at: other seasons.

### 33.6 Open questions

44, 46, 60 and 61 stand. 65 stands, on these trees:

| # | Question |
|---|---|
| 65 | Are the trees right now, drawn by species? |
| 66 | Should the city's trees that the LiDAR survey missed (267 in the test area) be added from the register, at the register's height? |
| 67 | Should autumn colour and blossom follow the species? |

## 34. The owner's review of the species build, and what is fixed (25 and 26 November, $0)

The owner looked at section 33's build and listed eleven points. Three were bugs and are fixed here; the others
are answers or their own steps. Release `f65f00199984` (all 60 stages ran; 287 gate entries pass, 0 fail, 380
entries in all). No threshold was changed.

### 34.1 The eleven points

| # | The owner's point | What it was | State |
|---|---|---|---|
| 1 | Trees where they should not be | 488 trunks stood on the face of a wall or a cliff: the survey gives a tree by its crown's top, which can hang over a drop | Fixed |
| 2 | Are trees as tall as the buildings? | Yes, there. The trees in the picture are measured at 21 to 30 m and drawn at 15 to 21 m (70%); the houses' eaves are 8 to 12 m up and their ridges 21 to 32 m; the green house's ground is 6 m lower | Answer |
| 3 | The cliffs | The look of the rock itself | Not done: its own step (question 46) |
| 4 | Weird patches | A road at a cliff's foot painted metres up the rock | Fixed |
| 5 | Is this the same in reality? | The picture did not arrive | Open |
| 6 | Weird pattern on some buildings | The same bug as 10 | Fixed |
| 7 | Things on cliffs | The picture did not arrive | Open |
| 8 | What happens to the trees when the leaves fall? | Today a crown only turns brown in winter. Bare branches are not drawn | Not done: its own step (question 68) |
| 9 | Rivers | The picture did not arrive | Open |
| 10 | Shadows are not smooth | Shadows were worked out on a grid of 0.5 m cells | Fixed |
| 11 | (empty) | | |

Of the pictures only the ones for points 1 and 2 arrived; the others came as copies of the second.

### 34.2 The three fixes

- **Trunks off faces (point 1).** A trunk on a cliff cell is put on the nearest ground that is not a face, within
  its crown's radius plus 1 m (1.5 m at least, 4 m at most); with none in reach the tree is left out
  (`trees.off_faces`, `scene.md`). 480 moved, 8 left out. New check TE13 (gate): no trunk on a cliff cell, 0.
- **Smooth shadows (points 6 and 10).** The height map is read between its cells (`hmAt` in the shader, `hm_at`
  in `light.py`), and the march starts 0.5 m off the surface along the level part of its normal, so a wall no
  longer catches lines from its own cells and a shadow's edge has no steps (`layer-09-light.md`).
- **No way up a cliff face (point 4).** A way's surface on a cliff cell is drawn only where the ground is within
  1 m of the ground under the nearest point of its centre line (`layer-04-transport.md` rule 1).

### 34.3 The first rebuild failed three checks, each from these fixes

Release `6001bad621ed` did not pass. The causes and what was done:

| Check | Result | Cause | Fix |
|---|---|---|---|
| L4.1 centre lines drawn | 182 of 88,462 samples not drawn | The cut compared the ground with the way's profile, which is 2 to 6 m off the terrain where a few ways cross a cliff cell | Compare with the ground under the centre line; never cut within 0.5 m of any centre line |
| V2 shadows, buildings off | 0.9677 (needs 0.97) | The check's reference had no normals for this view, the viewer does | The check reads the nearest surface's normal per pixel, as for the other views |
| C2b and X8b pan speed | 46 fps (needs 60) | Reading between cells is 8 reads per step of the march | Per block of 4 × 4 cells the viewer keeps a height nothing in the block reaches, and whether it holds a tree or a structure; cells are read only below that height (`heightmap.ts`). The shadows are the same |

Blocks of 16 cells gave 64.8 fps only, because 71 of the march's 110 steps fall within 16 m; blocks of 4 with the
tree and structure flag gave 83.

### 34.4 The build

| Check | Species build | Now |
|---|---|---|
| Gate entries passing | 286 | 287 (TE13 new) |
| L4.1 centre-line samples drawn | 1.0 | 1.0 |
| V3 viewer shadows against the reference (three views) | | 0.9923, 0.9881, 0.9981 |
| V2 the same, buildings off | | 0.9923 |
| L9.1 shadow direction, median error at 08:00, 13:00, 19:00 | | 7.51°, 9.5°, 7.66° |
| L5.1 no baked light, code art | 0 of 252, worst 3.2% | 0 of 201, worst 2.7% |
| C2b pan at 1:1, and the whole area | 94 and 120 fps | 82.9 and 91.6 fps |
| X8b pan in the tunnel view | | 94.2 fps |
| Tree layer | | 102.76 MB |

The viewer pans slower than before and passes with room: the price of the smooth shadows. 184 Python tests (3 new, on the
fixes) and 27 web tests (2 new, on the block tops) pass.

![The review's fixes, before and now: the wall pattern, the cliff patches, the trees on walls](img/test_review_fixes.jpg)

### 34.5 The painted area does not pass on this build

Painted release `f65f00199984_t4_0`, from the same 101 paintings ($0). Lines, seams and the vehicle detector
pass as before. **L5.1/L9.2 (no baked light) fails on 1 of 201 materials**: building 684's roof reads 9.25%
darker in shadow than lit (limit 5%); the other layers' worst is 2.1%.

The cause is how the roof is now measured, and the paint under it. The same 93 shadow pixels (a small sunken
flat piece of the roof, painted at 137, no darker than the roof around it at 136 to 139) used to be compared
with 2,074 lit pixels spread over the whole roof, because the old shadows scattered specks of self-shadow
everywhere; that gave 3.0%. With clean shadows the lit pixels beside it are 531, a lighter strip along the upper
roof (149). The paint on that roof is uneven by about 9%, and the check now sees it.

Tried: the painted method's own shadow line now uses the surfaces' normals, as the check and the viewer do
(`detail.py`); the result did not change. Not done: the limit is not raised and the roof is not excepted. If the
painted art is chosen (question 60), this roof needs evening out or a new painting before the painted area can
pass.

### 34.6 Not done

- The cliffs (points 3 and 7), the rivers (point 9) and bare winter trees (point 8): each its own step, none
  started.
- Point 5 is not answered.
- A short wavy patch of path on a cliff face at the right of the Bock view was seen and left.
- Looked at: the three places of the fixes before and now, the eight views of both viewers. Not looked at: other
  seasons, other hours than 13:00, evening and night.

### 34.7 Open questions

44, 46, 60, 61, 65, 66 and 67 stand. New:

| # | Question |
|---|---|
| 68 | Should broadleaved trees be drawn bare in winter (branches, no crown), with evergreens kept green? |
| 69 | Is the cliffs' look the next step? |

## 35. v1's cartoon look in the code art (26 November, $0)

The owner set the painted version aside ("don't need the painted version for now"), asked whether the code art can
move toward v1's cartoon style, and asked for samples of the cathedral to confirm the point. Four samples were
shown (today's colours as a cartoon; the same in v1's colours; that drawn harder, the closest to v1; a bright
toy-like one). The owner chose the third, C, and asked for the test area in it. This section is that build.

![Four views, before (left) and in v1's look (right): the old town, the cathedral, the Grund and the Bock at 13:00, the old town at 20:30](img/test_cartoon.jpg)

### 35.1 What changed

| Part | Before | Now |
|---|---|---|
| Houses by rule | many colours (pink, green, blue, ochre), red tile and slate | v1's family: honey, ivory, sand, gold, tan, a little chalk and brick, by fixed shares; every roof by rule is slate. A building with a known colour or roof keeps it (the cathedral's copper spire stays green) |
| Fills | grain, mottle and toned slabs on walls, roofs and stone | clean (`GRAIN` 0); stone joints stay |
| Roofs | courses and staggered joints | a light stroke down the slope every 0.9 m, and the courses |
| Windows, trim, plinth | grey-blue glass (59, 74, 90), near-white trim | v1's dark glass (38, 48, 70), cream trim, tan plinth |
| Light | soft Lambert, a near-white sun, a cast shadow keeping 0.42 of the sun | in steps: a face is lit, half lit (0.7) or not; a cast shadow on ground, roofs and trees is v1's deep blue (0.17, 0.20, 0.34 of white); an upright wall out of the sun stays warm (0.72, 0.62, 0.50); a roof or a crown never gets less than 0.22 of the sun |
| Line | 1 px, the palette's line colour | blue-black (22, 24, 40); from scale 0.4 one more pixel on the far side of a silhouette, from 0.75 a second on the near side |

Nothing of the light is in any tile: the layers stay evenly lit, shadows move with the hour, windows and lines
stay where the model has them, and no vehicle is in the art. The constants are in `palette.json` and `light.json`;
the rules in `art_a.py`, the light and look shaders, and the specs of layers 5, 9 and 14.

### 35.2 The first build, and the lemon walls

The first build (release `8b3cb3971729`) matched the approved sample at 16:30. At 13:00 it showed a flaw the sample
could not: walls in full sun were lemon (247, 247, 178), not v1's cream (246, 216, 166 to 251, 230, 187, measured
in v1's art of the old town). The cause: a cream wall lit by a warm sun goes past the screen's white, red first,
then green, and each channel was cut off on its own, so the hue moved towards yellow-green.

The fix is in the light pass: a colour lit past white keeps its hue. It is scaled back to white's level and mixed
towards white by `sun.toon.pale` (1.8) times how far over it was. Sunlit walls are now 247, 231, 183; half-lit
walls 247, 206, 136. A new gate keeps it so: V8 (L9.6), of the coloured pixels lit to the top at 13:00, at most
0.1% may be more than 6° of hue from the surface's own colour. A unit test shows the measure sees the old
behaviour (a turn of 16° on honey) and passes the new (under 4°).

### 35.3 The build

Release `cb3a620877b9`. 56 of 60 stages ran and passed: 157 gate entries pass, none fails.

| Check | Result | Limit |
|---|---|---|
| L5.1 / L9.2 no baked light (201 materials) | 0 fail; worst: buildings 4.7%, transport 2.1%, ground 1.3% | 5% |
| L5.2 building edges within 1 px | 97.3% | 95% |
| L5.2 window rows within 1 px | 99.7% | 95% |
| L5.8 church tracery within 1 px | 99.5% | 95% |
| V2 shadows without buildings match the reference | 99.2% | 97% |
| V7 look pass applied twice | 0 of 255 | 1 |
| V8 hue of what is lit to the top (62,475 px) | 0.0%; largest turn 4.4° | 0.1% over 6° |
| C2b panning, desktop | 76.5 fps | 60 |
| X8b panning in tunnel view | 93.6 fps | 60 |

186 Python tests (2 new: the houses' colours by rule, the hue measure) and 27 web tests pass.

### 35.4 Two checks did not run: gates G1 and G3 are not passed for this release

`check_no_cars` (brief 9, no vehicle painted into the art) and `check_cutaways` (its detector part) stopped with an
error, in both builds: the detector's model, `google/owlv2-base-patch16-ensemble`, is no longer in the laptop's
Hugging Face cache. The cache folder was emptied at 00:44 on 26 November, before the first build started; no
command of this work did it. The checks run offline on purpose and download nothing. With them not run, G1 and G3
are skipped, so this release has no gate result. Nothing was worked around. The model has to be downloaded again
(about 620 MB, free), which needs the owner's word; then the two checks and the gates run in a few minutes, with
no rebuild.

There is no reason to expect a painted car: the art code draws none. That is an expectation, not a result.

### 35.5 Seen, and left for the owner

- At 20:30 most of the ground lies in long cast shadows and is almost black-blue; squares and streets are hard to
  read. This is the cost of C's deep shadow, as the samples page said. Not changed.
- L5.1's worst figure for buildings is 4.7% against a limit of 5%: close.
- Cliffs, ground, roads, water and trees are drawn as before; only the light and the line changed on them.

### 35.6 Not done

- The two detector checks and the gates (35.4).
- The painted area was not remade and is not in this style.
- Looked at: eight views (the whole area, the old town, the cathedral, the Grund, Clausen, streets close up, all
  at 13:00; the old town at 20:30; the Grund at 23:00) and the cathedral at 16:30, in summer. Not looked at: other
  seasons, a phone.

### 35.7 Open questions

44, 46, 65, 66, 67, 68 and 69 stand. 60 (which art for the city) is set aside with the painted version; 61 (more
of v1's contrast) is answered by this style. New:

| # | Question |
|---|---|
| 70 | May the detector's model be downloaded again, so the two checks and the gates can run? |
| 71 | Should cast shadows be lighter when the sun is low, so the evening stays readable? |

## 36. The colours in the cartoon look: real roofs, the houses' colours back (26 November, $0)

Shown section 35's build, the owner asked: "why all roofs are gray? was it like this before?". Told that sample C
makes every roof slate as v1 does, and that the build before had about 23% tile by a rule and not from data, the
owner chose the real roofs from the photo and v1's darker, bluer slate, then said: "also other colors can be more
cartoonish not just the gray", "not just the roof, bring back diffrent bulding colors as well" and "but the art
style remains, remember that". The art style is unchanged in this section: clean fills, light in steps, deep blue
shadows, the bold line, the strokes down the roofs. Only colours changed.

![Four views, before the cartoon look (left) and now (right): the old town, the cathedral, the Grund and the Bock, Clausen, at 13:00](img/test_cartoon_colours.jpg)

### 36.1 Roofs from the orthophoto

A new part of the scene, `scene_roofs` (`v2/data/scene/roofs.py`; spec: scene.md, "Roofs"), reads each building's
roof covering from the 2023 orthophoto. The photo classes the roof and never colours it. Result on the test area:

| | Roofs |
|---|---|
| Buildings | 1,135 |
| Read by the photo | 1,111 (97.9%) |
| Slate (plain 407, warm grey 240, dark 233, blue 116) | 996 |
| Tile (brown 2, bright 1) | 3 |
| Flat: grey 84, under gravel 25, planted 3 | 112 |
| Not read (too small, under trees, in shadow): slate by rule | 24 |

So the real pitched roofs of the test area are slate: tile is 0.3% of those read. Asked whether some tile should
come back by rule all the same, the owner said "yes show me results"; shown the old town with the real roofs, with
12% and with 23% of roofs in tile, the owner chose "Real roofs only". There is no tile rule.

Not known: whether the photo moves a tall building's roof off its footprint. The inset of 1.2 m and the median
guard against it; on the 40 warmest roofs looked at, the footprint's centre lay on the roof.

### 36.2 Colours measured in v1's art

v1's own colour of each surface was measured in v1's art over five windows, by the built release's surface kinds:

| Surface (its commonest colour) | v1 | Section 35's build | This build |
|---|---|---|---|
| Slate roof | 106, 115, 129 | 148, 152, 149 | 115, 125, 144 (lit), 102, 112, 132 (half lit) |
| River | 24, 78, 92 | 61, 125, 116 | 24, 78, 92 |
| Asphalt | 146, 136, 131 | 163, 151, 125 | 151, 144, 133 |
| Sunlit wall | 247, 211, 152 | 247, 214, 148 | by the house's colour |
| Lawn | 142, 148, 57 | 137, 143, 62 | 136, 146, 68 |

The river is v1's exactly. The slate is a little lighter and bluer than v1's and the asphalt a little lighter;
neither was tuned further.

The cause of the grey slate, the beige asphalt and the pale river was one thing: the sun of section 35 was yellow
(a white surface lit 1.18, 1.12, 0.97), and it took the blue out of everything. v1 keeps each surface's own
colour. Now the sun is nearly white (`grade.day_tint` 1.0, 0.95, 0.84: a white surface lit 1.20, 1.17, 1.10), and
the palette holds v1's slate, river and asphalt. An upright wall out of the sun is a little warm only
(`sun.wall_shade` 1.15, 1.07, 0.96), so a blue or a green house keeps its colour in shade. The most saturation a
pixel may have went from 0.68 to 0.76 (`look.sat_max`): v1's river is 0.74.

### 36.3 The houses' colours

The 13 facade colours by the building's id are back, as before the cartoon look, each stronger (saturation about
1.3 times and a little more; pink and rose kept pink). No data says what colour a house is (the photo is from
above), so this stays a rule. Section 35's family of seven creams is gone.

### 36.4 A seam in the ground, found by the darker river and fixed at its cause

The first build of these colours failed S-ground: a step of 3.18 against a limit of 3.0, at one tile border on a
riverbank (2.64 in every build before, just under the limit). It was not the tile's coding (that leaves about 1.0
there at any quality). The ground's classes are rasterised per tile, and the image library's polygon fill rounds
each vertex to a whole pixel, a negative one (a vertex left of or above the tile's canvas) towards zero. So an
edge that leaves the canvas moved by up to a pixel with the tile, and on a steep bank the border between water
and rock moved by several screen pixels: 738 pixels differed between the two tiles and one render across their
border. The darker river made the old difference larger in colour.

Fixed in `render.py` (`fill_mask`): an even-odd scanline fill on the pixels' centres, every crossing worked out
from the polygon's own edges. On 2,000 random polygons it gives the same pixels after any whole-pixel shift and
the same as the exact test of each centre; a unit test holds it. At the failing border 0 pixels now differ.
S-ground is 1.17, S-water 0.0 (0.98 before: the water's areas had the same fault), S-transport 1.11. The limit was
not touched.

Not done: the transport layer's lines (rails, lane dashes) are still drawn by the image library's line; its seam
figure is 1.11.

### 36.5 The build

Release `d81df90323dd`. All 62 stages ran and passed (2 new: `scene_roofs`, `check_roofs`): 293 gate entries
pass, none fails; gates G1 and G3 pass. The detector's model was downloaded again with the owner's word ("do it":
`google/owlv2-base-patch16-ensemble`, 620 MB, to the local cache, with no account token sent), so the two checks
that could not run in section 35 ran here.

| Check | Result | Limit |
|---|---|---|
| No painted vehicles (detector, 951 tiles, 7 layers) | 0 detections | 0 |
| L5.1 / L9.2 no baked light (201 materials) | 0 fail; worst: transport 3.0%, buildings 1.6%, ground 1.3% | 5% |
| L5.2 building edges within 1 px | 96.9% | 95% |
| L5.2 window rows within 1 px | 99.7% | 95% |
| L5.8 church tracery within 1 px | 99.3% | 95% |
| S seams: ground, water, transport | 1.17, 0.0, 1.11 | 3.0 |
| RF1 roofs read by the photo | 97.9% | 85% |
| V2 shadows without buildings match the reference | 99.2% | 97% |
| V8 hue of what is lit to the top (49,592 px) | 0.0%; largest turn 4.6° | 0.1% over 6° |
| C2b panning, desktop | 73.9 fps | 60 |
| X8b panning in tunnel view | 83.4 fps | 60 |

191 Python tests (5 new: four on the roofs' classing, one on the fill) and 27 web tests pass.

The building edges' score fell from 97.3% to 96.9%. Not looked into: the limit is 95%.

### 36.6 Seen, and left for the owner

- At 20:30 most of the ground still lies in long, almost black-blue shadow (question 71).
- The riverbank where the seam was has a jagged edge of rock into the water. It is the same in every build; it
  belongs to the rivers' step (point 9 of the review).

### 36.7 Not done

- Cliffs, the rivers' edges, bare winter trees: each its own step. For the cliffs the owner said: "I have so much
  input so at that point ask me questions".
- The painted area is not remade.
- Looked at: the eight views and the cathedral at 16:30, in summer. Not looked at: other seasons, a phone.

### 36.8 Open questions

44, 46, 65, 66, 67, 68, 69 and 71 stand. 70 (the detector's model) is answered: downloaded, the checks ran.

## 37. The cliffs: rock drawn from a photo of the Bock (26 November, $0)

The cliffs were point 3 of the owner's review ("I don't like the cliffs at all"), and the owner had said: "about
the cliffs I have so much input so at that point ask me questions". So the step began with questions, and each
build was shown before the next. The art style is unchanged: flat colour, no light painted in, the map's own line.

![The Bock before (top left) and now (top right), and the Corniche cliff and the Bock in the new build (below), at 13:00](img/test_cliffs.jpg)

### 37.1 What the owner said, in order

1. Asked first, the owner disliked the horizontal stripes, the colour, the green patches on the rock, and the
   shape and edges; wanted built walls told apart from natural rock; and said: "first you need to do research to
   see how luxembourg city cliffs and walls from the old castles looks likes" and "remember we want to retain the
   cartoonish style".
2. Shown the research, the owner asked for samples in v1's manner on a small cliff. Of four: "no, too unified and
   repeated". Of three uneven ones the owner chose E (uneven pillars of stacked blocks), then: "but the green
   patches are not good" and "the walls merging into cliffs are not good as well".
3. Built with E, and with every built wall on a face drawn as a band of grey stonework from the wall data. The
   owner: "nope not good at all. probably you need to simplify it and not stick to reality because you don't have
   enough data on the realityt", and of the bands, sheets and lines over the Bock: "I am talking about these
   things which does not make sense".
4. With those gone, of the Bock still drawn in E's blocks: "no noo, what is this? find a real photo of this cliff
   and compare".
5. Shown the rock redrawn from the photo: "what about the rough edges". With the edges smooth: "looks good".

### 37.2 The photo, and the rock drawn from it

The photo is the Bock's south-east face seen from Neumünster Abbey (Paul Braun, Wikimedia Commons, CC BY 4.0). It
was used to look at, on a private comparison page with its credit; it is not in the repository and no pixel of it
is in the art.

| In the photo | In E's blocks | Drawn now |
|---|---|---|
| One massive face, pale gold, nearly one colour | Four tones in stripes | One pale colour in three near tones, in broad patches |
| Five or six big dark clefts across the face | A thin black cleft every 3 m | A big cleft about every 11 m, wandering, opening and closing up the face, its right side a tone darker |
| No blocks: fine rough bedding | Blocks with black joints, like bricks | Short faint level strokes; no joints, no ink |
| Dark stains running down | None that read | Faint stains |

The rock's colour at a pixel comes from the pixel's place in the world only (`v2/layers/cliffs.py`, `rock`), so a
tile and its neighbour agree and the light is still added by the viewer. Low faces (under 3.5 m: a terrace's or a
garden's wall) are dry stone in the rock's colours.

### 37.3 A rock face is one thing

- **Where rock is.** The scene's cliff cells, the steep cells within 2.5 m of them, and the enclosed gaps between
  them under 60 m²: no patch of lawn inside a face.
- **Walls.** On or within 5 m of a rock face no wall is drawn; the face is drawn, as rock. The rule is applied
  along each wall, and a piece under 15 m left over between or beside such stretches is not drawn either.
- **Ways.** A path or steps lying on a high face along 30% or more of its length is not drawn, nor is the side of
  a raised way hanging down a face. In the map's ground model the paths on the walls' tops fell down the face.
- **No form shading and no slope hatching on rock.** The hatching was the speckle along the rim.

### 37.4 The rough edges

The saw teeth were the ground model's half-metre cells: the rock's border was read cell by cell. A yes/no grid is
now turned into a smooth field and read between the cells, cut at one half (`grid.soft_mask`, `grid.read_soft`).
A plain blur would wipe out a narrow upright face, so parts narrower than three cells keep their full value. The
answer at a place is the same in any tile. Lawn borders had the same teeth and take the same reading
(`groundcover.vegetated`), which changes the lawns' edges across the whole area. How far they moved was not
measured.

### 37.5 The first build of this version failed three checks

Release `3c7dc05be562`: 57 of 62 stages. Each failure was looked into and fixed at its cause; no limit was
changed.

| Check | What it said | Cause | Fix |
|---|---|---|---|
| D-relief, no painted vehicles | One "bus", score 0.162 (limit 0.1), tile 117_69 | An 8 m piece of a long wall along the Corniche, left over by the 5 m rule, with its coping and foot line | The rule along each wall with the 15 m leftover rule; the coping and foot line drawn along a wall removed. That tile now has no wall pixel and scores 0.009 |
| L4.6, bridge ends | 377 samples with a gap | The check counted the paths on rock faces that are left out on purpose | The check counts them apart (408 of 5,249 in the final build) and reports the number; 0 gaps |
| L5.1 / L9.2, no baked light | Rock 8.0% brighter in the photo sun's shadow (limit 5%) | The check compares medians of "inside" pixels, and took a change of the surface's direction for an edge. On a cliff that left 0.9% of the rock's pixels, and the median of a surface drawn in three flat tones jumped a tone. Over all inside pixels (1.74 million in shadow, 1.58 million lit) the medians differ by 0.16% and the means by 0.64% | On the ground layer a change of direction is no longer an edge: the ground's colour does not depend on it (L1.2 checks that). Other layers are sampled as before |

The third fix changes how the check samples every ground class. In the final build the ground's worst figure is
1.0% (it was 1.3% in section 36's build).

### 37.6 The build

Release `e679f79eb121`. All 62 stages ran and passed: 293 gate entries pass, none fails; gates G1 and G3 pass.

| Check | Result | Limit |
|---|---|---|
| No painted vehicles (detector, 7 layers) | 0 detections | 0 |
| L5.1 / L9.2 no baked light (200 materials) | 0 fail; worst: transport 3.0%, buildings 1.6%, ground 1.0% | 5% |
| L1.2 ground not shaded: rock, north against south slopes | 0.6% | 2% |
| L2.2 walls drawn along under 90% of their length (of 340) | 0 | 0 |
| L4.6 gaps at bridge ends (of 5,249 samples) | 0; 408 on rock faces counted apart | 0 |
| L5.2 building edges within 1 px | 96.9% | 95% |
| L5.2 window rows within 1 px | 99.7% | 95% |
| S seams: ground, relief, transport | 1.16, 0.0, 1.11 | 3.0 |
| L8.4 depth steps at tile borders against the tiles' middles | 0.94 | 1.5 |
| V2 shadows without buildings match the reference | 99.2% | 97% |
| C2b panning, desktop | 78.6 fps | 60 |
| X8b panning in tunnel view | 95.7 fps | 60 |

199 Python tests (8 new, on the rock, the two stoneworks, the rock zone, the smooth border and the leftover piece
of wall) and 27 web tests pass.

### 37.7 Seen, and left for the owner

- The grey wall on top of the Bock and the casemates' dark openings are in the photo and not on the map. No data
  says where they are. They could be placed by rule (question 72).
- The terraces' dry-stone walls below the Bock read darker and busier than the rock above them.
- At 20:30 the faces lie in near-black shadow, as the rest of the ground does (question 71).

### 37.8 Not done

- The rivers' edges and bare winter trees: each its own step.
- The painted area is not remade.
- Looked at: the Bock, the Corniche cliff, the Grund and the whole area at 13:00, the Bock at 20:30 and 23:00, in
  summer. Not looked at: the cliffs of Clausen and Pfaffenthal close up, other seasons, a phone.

### 37.9 Open questions

44, 46, 65, 66, 67, 68, 69 and 71 stand. New:

| # | Question |
|---|---|
| 72 | Should the grey wall on top of the Bock and the casemates' openings be drawn, placed by rule? |

## 38. The rivers' edges, riverside trees and the casemates' openings (26 November, $0)

The rivers were point 9 of the owner's review ("the rivers are not good"; the picture sent with it did not
arrive). The Bock's top wall and openings were question 72. Each was shown as a small sample first, and the owner
chose. The art style is unchanged.

![The Alzette by Neumünster Abbey before (top left) and now (top right), and the Bock with the casemates' openings (below), at 13:00](img/test_rivers.jpg)

### 38.1 What the owner chose, in order

1. To merge pull requests 28 to 31 (crossings, trees, the cartoon look and its colours, the cliffs) into `v2`.
   Done.
2. For the Bock's wall and openings: "Show a small sample first". Of two samples, the openings without the wall.
3. For the next step: the rivers' edges. Of two samples, the one with a pale stone edge along every bank, as v1's
   river has.

### 38.2 Two faults in the rivers

Looked at close, the river had two faults.

| Fault | Cause | Fix |
|---|---|---|
| The far bank was saw-toothed | The terrain held the water's level only on the 0.5 m cells whose centre is in the water. Read between the cells, the bank's rise began inside the water area, and the water drawn up it showed the cells as teeth | The level is held on every cell in the water or within a cell's diagonal of it, each taking the level of the nearest water cell (`render.hold_water`). The ground is flat at every point of the water area and the bank rises outside it. The water's edge is the area's own line |
| Trees by the water were bare poles | A crown was narrowed until at most 30% of its disc lay over buildings or water, with no least width. In the test area 265 crowns were narrowed, 222 of them by the water; 51 were under 0.6 m in radius and 131 under 45% of their shape. A poplar at E 77659, N 75100 was drawn 0.18 m in radius for a shape of 2.6 m: a pole in the Alzette | Water no longer narrows a crown (a crown hangs over a river). Over buildings a crown is never narrowed under half its shaped radius (`trees.thin`, `min_thin_share`). 44 crowns are narrowed now, 24 of them held at half width. New check TE3c (gate): no crown under half its shape, 0 |

The flat ground reaches 0.71 m outside the water's line. In the test area that lowers the ground under 41
half-metre samples of paths' centre lines and near 5 bridge ends; the bridge-end check (L4.6) finds no gap and no
step over 1.28 px.

### 38.3 The stone edge

The outer 0.7 m of a river's own area is drawn as plain pale stone on the water's level (ground class `quay`,
`ground.quay`); the water is the area drawn in by that much, with its paler shallows inside. In the test area
that is 5,360 m² of stone along 7.6 km of bank, of 53,200 m² of river.

- **Why inside the river's area.** The bank's line stays where OSM has it. The other way, flat stone 1.5 m outside
  the water, was measured and turned down: it would sink 672 samples of riverside paths and 22 bridge ends (the
  bank rises a median of 0.64 m over 1.5 m; a tenth of it more than 2.14 m).
- **Every bank of a river gets it.** The data does not say which bank is walled and which is a meadow's. On the
  meadow banks there is no stone in reality.
- **Ponds, pools, basins and the fish pass get none.** They are water to their own line.

### 38.4 The casemates' openings

The photo of the Bock shows a row of dark openings under the top wall. An opening is drawn where the line of a
gun branch of the casemates' hand model (`v2/data/structures/casemates.json`: 25 branches, 13 facing south)
comes out of the rock: an arch 1.8 m wide and 2.1 m high, its sill 0.4 m over the branch's floor, in one dark
brown (`relief.casemate_opening`; `cliffs.gun_branches`, `cliffs.openings`). Eight show in the view of the
south-east face. The model is placed by hand, not surveyed, so an opening is about where a real one is.

The grey wall on top of the Bock is not drawn: placed by rule it came out thin and uneven, and the owner chose
the sample without it.

### 38.5 The first build failed one check

Release `a77edb715d81`: 59 of 62 stages. No limit was changed.

| Check | What it said | Cause | Fix |
|---|---|---|---|
| D-water, no painted vehicles | One "boat", score 0.108 (limit 0.1), tile 123_69 | Nothing is drawn there. At E 78017, N 74870 the end of a 3 m bank stands in front of the river and hides 4.6 m of it, which cuts a gap in the water layer. The detector looked at the layer alone on black, where the gap reads as a dark hull. The gap was in the last build too (score under 0.03); the water's line 0.7 m further in makes it stand out more | The detector looks at the water in its bed, over the ground layer (`owl_detect.py`, `under`). The layer's own pixels are unchanged, so anything painted in it is seen as before. The same tile then scores under 0.03 |

### 38.6 The build

Release `a77edb715d81` (the same layers; the checks run again with the fix). All 62 stages ran and passed: 294
gate entries pass (TE3c new), none fails; gates G1 and G3 pass.

| Check | Result | Limit |
|---|---|---|
| No painted vehicles (detector, 7 layers; the water in its bed) | 0 detections | 0 |
| L3.1 drawn water against its area (1,335,821 water pixels) | 0 off | 0 |
| L4.6 gaps at bridge ends (of 5,249 samples) | 0; largest step 1.28 px | 0; 2 px |
| TE3 largest share of a crown over buildings | 0.30 | 0.32 |
| TE3c crowns under half their shape | 0 | 0 |
| L5.1 / L9.2 no baked light (201 materials) | 0 fail; worst: transport 3.0%, buildings 1.6%, ground 1.0% | 5% |
| L1.2 ground not shaded, north against south slopes (worst class: dry stone) | 0.8% | 2% |
| L5.2 building edges within 1 px | 96.9% | 95% |
| L5.2 window rows within 1 px | 99.7% | 95% |
| S seams: ground, relief, water, transport | 0.86, 0.0, 0.0, 1.11 | 3.0 |
| L8.4 depth steps at tile borders against the tiles' middles | 0.95 | 1.5 |
| V2 shadows without buildings match the reference | 99.3% | 97% |
| C2b panning, desktop | 81.2 fps | 60 |
| X8b panning in tunnel view | 95.9 fps | 60 |

TE3b (report only): 23 crowns held at half width still lie over a building by more than 30% of their disc.

203 Python tests (4 new: a crown over a building is narrowed but never to a pole; no blockers, no narrowing; an
opening is an arch on its branch's line at its floor; water is flat up to its own edge and the bank rises outside
it) and 27 web tests pass.

### 38.7 Seen, and left for the owner

- The stone edge runs along the meadow banks too, where there is none in reality.
- At the map's overview scales the stone edge is a thin pale line, hardly seen.
- Eight openings show on the Bock's south-east face. At night they are dark holes; nothing lights them.
- Looked at: the Alzette by the abbey close up and wide, the lock, Clausen, the Bock, the Corniche stretch and
  twelve overviews of the whole area at 13:00; the abbey, the Bock and the stretch at 23:00; in summer. Not looked
  at: every reach close up, other seasons, a phone.

### 38.8 Not done

- The grey wall on top of the Bock (the owner's choice).
- Walled banks told from meadow banks: no data.
- Bare winter trees (question 68) and the evening's shadows (question 71): each its own step.
- The painted area is not remade.

### 38.9 Open questions

Question 72 is answered: the openings, without the wall. 44, 46, 65, 66, 67, 68, 69 and 71 stand. No new
question.

## 39. The evening's light: the golden hour begins earlier; winter trees chosen (26 November, $0)

Questions 71 (the evening is too dark) and 68 (trees in winter) were shown as small trial pictures, made without
a build: the viewer with trial light settings, and a trial drawing of the trees in a preview window.

![The abbey at 20:30 on 24 June as it was (top left) and with the golden hour begun (top right); winter as it is, brown crowns (bottom left), and the trial of bare trees (bottom right)](img/test_evening_winter.jpg)

### 39.1 What the owner chose

1. To merge pull request 32 (section 38) into `v2`. Done.
2. The evening, of three samples at 20:30 on 24 June (as it was; cast shadows lighter when the sun is low; the
   golden hour beginning earlier): the golden hour beginning earlier.
3. Trees in winter, of two samples (as now: every crown brown; broadleaved trees bare, evergreens green): bare
   branches. It is its own step and is not built here (39.4).

### 39.2 The evening

On 24 June at 20:30 the sun is 10° up and sets at about 21:45. The golden hour's light (warm sun, the sky light
1.5 times day's, a fill light, long shadows that fade with their length) began only under 6°, at about 21:00.
Until then the long shadows were as dark as noon's, and they cover most of the valley: the valley floor and the
river were nearly black.

The golden hour now begins at 14° and is full from 6° (`light.json`: `grade.golden_deg` [0, 14],
`golden_full_deg` 6; before: [0, 6] and 3.5). On 24 June that is from about 20:00. Nothing else of the light is
changed, and the light above 14° is the day's as before. The mornings change the same way.

The unit tests of the hour's light read the day's threshold from the settings, and a new one holds that at 10°
the sky light is lifted and the shadows are soft. 28 web tests and 203 Python tests pass.

### 39.3 The build

Release `50ac94ba529d`. The layers' stages take the light settings as an input, so all 62 stages ran again. All
62 pass: 294 gate entries pass, none fails; gates G1 and G3 pass.

- **The picture is the sample's.** The built view of the abbey at 20:30 on 24 June is the chosen sample pixel for
  pixel (largest difference 0), and the same view at 13:00 is section 38's build pixel for pixel.
- **The pan speed check failed twice before it passed, and not from this change.** C2b gave 50.7 and then 43.2
  frames per second (limit 60) while another program's browser tests were loading the machine (load average 6 to
  8). Measured back to back under the same load, the old and the new settings pan at the same speed: 73.9 and
  71.2 against 69.5 and 70.4 at night, 69.1 and 68.4 against 69.0 and 69.1 at 20:30, a frame taking 0.1 to 0.2 ms
  in each. Run again with the machine quieter, the check gave 75.1. The tunnel view's pan (X8b) passed at 61.2 in
  the loaded run (95.9 in section 38's). No limit was changed.

| Check | Result | Limit |
|---|---|---|
| No painted vehicles (detector, 7 layers) | 0 detections | 0 |
| L5.1 / L9.2 no baked light (201 materials) | 0 fail; worst: transport 3.0%, buildings 1.6%, ground 1.0% | 5% |
| L9.1 shadow direction at 08:00, 13:00, 19:00 (median error) | 7.5°, 9.5°, 7.7° | 10° |
| V2 shadows without buildings match the reference | 99.3% | 97% |
| K3v a cutaway's opening is its colour times the one sky light, at 13:00, 21:18 and 23:15 | 0 pixels off | 0 |
| C2b panning, desktop | 75.1 fps | 60 |
| X8b panning in tunnel view | 61.2 fps (machine loaded) | 60 |

### 39.4 Next: bare trees in winter (not built)

The trial drew a broadleaved tree (every type but conifer) as its trunk, a branch from the trunk's line to the
middle of each leaf clump the tree has in summer (`crown_lobes`: the clumps of one tree share a group), a twig
from there to each of the clump's tufts, and the trunk's line on up to the highest clump; a small tree (one
shape) as five short branches. Branches are flat strips turned to the camera, 0.16 to 0.34 m wide at the trunk
and 0.13 m at the tip, twigs 0.11 to 0.13 m, in the species' bark colour. Conifers keep their crowns, a little
duller. Seen in the trial:

- With the map's black outline the branches came out as black scribbles; without an outline on or beside a
  branch they read as bark.
- The bare trees cast no shadow in the trial (the shadow height map takes crowns only).
- It needs a second set of tree tiles for winter, which the viewer shows in that season. How much longer the
  build is and how much larger the winter download was not measured.

### 39.5 Not done

- Bare winter trees (39.4).
- Not looked at with the new evening: other dates than 24 June, the morning, a phone.

### 39.6 Open questions

71 is answered (the golden hour begins earlier) and 68 is answered (bare branches, evergreens green; to be
built). 44, 46, 65, 66, 67 and 69 stand. No new question.

## 40. The viewer on a large window: no trees, no bridges, no shadows (27 November, $0)

Shown the evening's build in the local viewer, the owner sent a picture of the Corniche's footbridge at 20:30
and asked what was happening: "I can see a lot similar to it". The picture had no trees, no railings on the
bridge and no cast shadows. It was a fault of the viewer's loading, not of the art.

### 40.1 Cause

| Step | What happened |
|---|---|
| The window | 2552 x 1278 at two device pixels a pixel: a canvas of 5104 x 2556 |
| Its first view | Asks for 1,947 files at once: three files a tile, seven layers, and each tile's coarser parents |
| The browser | Refused 549 of them (`net::ERR_INSUFFICIENT_RESOURCES`): 183 of 643 tiles failed |
| The viewer | Never asked for a failed tile again |
| The shadow map | Is loaded after the first whole view, which never came: no cast shadows |

Every check and every picture taken before used a window of 1600 x 1000 or smaller, where nothing is refused. A
1728 x 1000 window at two device pixels a pixel did not show it either.

### 40.2 The fix

- **One queue for every file** (`v2/web/src/loadq.ts`): at most 32 loads at a time, in the order asked. A request
  the network fails is made again, three times in all.
- **A tile no longer wanted is not loaded.** When a waiting tile's turn comes and no frame has asked for it in 8
  frames, it is dropped, so a view reached by a fast zoom does not wait behind the views passed on the way.
- **A tile that still fails is asked for again** by the next frame that needs it: after 1 s, doubling to 30 s.
- **New gate check C5** (`viewer_checks.mjs`): the owner's window size, zoom 0.5 over the old town. No request
  refused or failed (C5), every tile of the view and the shadow map loaded (C5b).

### 40.3 Results

The same window and view, on release `50ac94ba529d`:

| | Before | After |
|---|---|---|
| Requests refused | 549 of 1,947 | 0 of 2,056 |
| Tiles failed | 183 of 643 | 0 of 643 |
| Shadow map loaded | no | yes |
| First whole view | never | 8.4 s |
| First view, 1400 x 820 window | 0.45 to 0.57 s | 0.40 to 0.43 s |

In the owner's own browser at that window size, after the fix: 643 of 643 tiles, shadows on.

The build: all 62 stages pass, 296 gate entries pass (C5 and C5b new), none fails; gates G1 and G3 pass. The
art is unchanged, so the release is still `50ac94ba529d`. C5 0 refused of 2,019 requests; C5b 0 not loaded; C2a
first view 0.10 s (limit 0.5); C2b panning 81.8 fps (limit 60); X8b panning in tunnel view 113.0 fps (limit 60).
33 web tests (5 new) and 203 Python tests pass.

### 40.4 Not done

- The first whole view of a window this large takes 6.6 to 9 s on the local server: it loads every coarser level
  of every tile. Not looked at.
- With everything loaded, the top edge of the wall under the houses above the footbridge is ragged. That is the
  drawing; it was not worked on.
- A phone and other browsers than Chromium were not tried.

### 40.5 Open questions

44, 46, 65, 66, 67 and 69 stand. No new question.

## 41. Notes on places in the viewer (27 November, $0)

With the loading fixed, the owner sent a second picture of the Corniche's footbridge, zoomed in about three
times, asked what was happening there, and asked: "how can I give you feedback on specific places?" Until now
only a picture could say where.

### 41.1 What the picture shows

Everything was loaded. The faults are in the drawing, all on the steep ground between the upper town and the
valley. Found by switching layers off and asking the map what it has at each spot:

| In the picture | What it is |
|---|---|
| A cobbled band across the cliff | Footpaths and steps from OpenStreetMap (ways 911838410, 825778398 and others), drawn onto the face they climb |
| Rock patches and a dark outline in the grass | The relief layer: rock wherever the ground model is steep, cell by cell |
| Saw-tooth tops of walls and cliffs | The ground model's 0.5 m cells at the edge |
| A strip of windows inside the rock | A building (object 1102) partly covered by the rock around it; the cause was not looked for |
| White blocks on the footbridge | Its parapet (layer 6) |

The view was at about three screen pixels a map pixel, so each fault is three times its drawn size. None of
this is fixed in this step.

### 41.2 What was built

- **Review notes** (`?review`, `v2/web/src/notes.ts`). A right-click or Alt-click on a place asks for a note.
  The note keeps the map pixel, the scale, the hour, the date and what the map has there. A numbered pin stands
  on the place. The panel lists the notes: a click goes to one, × removes it, "Copy notes" gives them as text
  with a link to each place.
- **Where the notes are kept.** In the browser (`localStorage`), and the dev server keeps a copy in
  `<ISOLUX_DATA>/v2/<area>/review_notes.json`, outside the repository (`POST /notes`, `vite.config.ts`).
- **The address follows the view.** Once the view rests, `x`, `y` and `z` are written to the address (and `hour`
  when it was set), so the address of any view opens that view again.
- **New gate check C6** (`viewer_checks.mjs`): a note's pin is on the place clicked and moves with the map, the
  note is kept over a reload, the address follows the view and opens the same view, and without `?review` there
  is no note, pin or panel.

### 41.3 Results

All 62 stages pass, 297 gate entries pass (C6 new), none fails; gates G1 and G3 pass. The art is unchanged:
release `50ac94ba529d`. C6 0 faults; C5 0 refused of 2,019 requests; C2a first view 0.10 s (limit 0.5); C2b
panning 88.7 fps (limit 60); X8b 111.6 fps (limit 60). 38 web tests (5 new) and 203 Python tests pass.

### 41.4 Not done

- The notes tool was tried in headless Chromium, and the owner's first notes came through it from their own
  browser. A touch screen has no way to add a note.
- The faults of 41.1 are not worked on. They are slope and cliff faults: the owner's notes come first, then
  small samples.

### 41.5 Open questions

44, 46, 65, 66, 67 and 69 stand. No new question.

## 42. The owner's first notes: a floating building, a tree at a wall, pits in a square (27 November, $0)

The owner left nine notes on the map with the notes tool of section 41. Each was looked at in the build's data.
Three had one clear cause and a rule that fixes it everywhere; they are fixed in this step. The other six need
the owner's choice between samples first.

### 42.1 The nine notes

| # | The note | Where | Cause | In this step |
|---|---|---|---|---|
| 1 | "this is totally wrong" | Terrace above the Corniche's footbridge | Paths and steps drawn over the rock face, ragged wall tops, rock patches where the ground model is steep | no (cliffs) |
| 2 | "seems wrong, building inside cliff" | Below the Corniche | Building 580: base at 287.8 m, ground at its outline up to 297.6 m; the rock is drawn in front of its lower floors | no (cliffs) |
| 3 | "top surface of bridges for train tracks seems wrong" | Railway viaduct | The deck is one plain slab: no ballast, no parapet | no (bridges) |
| 4 | "what are the holes inside the yard for?" | Place Guillaume II | Pits 2 to 4 m deep in the LiDAR ground | **fixed** |
| 5 | "top of flat buildings look dull" | Kirchberg side | A flat roof is one plain colour | no (roofs) |
| 6 | "building is floating" | Pfaffenthal | Building 240: base at 246.9 m, ground at its outline 243.8 m | **fixed** |
| 7 | "tree in the building" | Pfaffenthal | Birch 9832 stood 0.40 m from the wall of a building whose eave is 2.4 m high | **fixed** |
| 8 | "where are the legs of the bridge?" | Red Bridge | Only the hand-modelled railway viaducts have piers; every other bridge is a deck with sides | no (bridges) |
| 9 | "bridge is floating" | Béinchen | The same | no (bridges) |

### 42.2 What was built

- **Walls reach the ground** (`geometry.wall_skirts`, `buildings.skirt`). ACT gives each building one ground
  height; the LiDAR ground at its outline can lie lower. Along every outline edge the ground is sampled each
  0.5 m, on the edge and 0.5 m outside it. Where the base is more than 0.1 m over the lowest ground, the wall is
  continued down to 0.5 m under it. The added face lies in its wall's plane and is drawn as the wall's plinth.
- **Trunks keep off walls** (`trees.off_walls`, `trees.wall_clear`). A trunk nearer than 1.5 m to a building's
  outline is put straight out from the wall, 1.5 m from it. It is left out where that place is nearer than 1.5 m
  to any building, in water, or on a cliff cell.
- **Pits in paved squares are filled** (`terrain.fill_pits`, `terrain.square_pits`; the owner chose "fill them
  flat"). Inside an OSM pedestrian area, a dip more than 1 m under the square's level and at most 150 m² is put
  at that level. Larger dips are kept as the square's own shape.
- **New gate checks.** L5.9: no building's base stands over the ground at its outline without walls down to
  it. TE3d: no trunk nearer than 1.5 m to an outline. TR8: filling the pits a second time fills nothing.

![Note 4: Place Guillaume II, before and after, at 13:00](img/test_a_notes_square_pits.jpg)
![Note 6: the building in Pfaffenthal, before and after](img/test_a_notes_floating_building.jpg)
![Note 7: the birch at the wall, before and after](img/test_a_notes_tree_at_wall.jpg)

### 42.3 Results

All 62 stages pass; 300 gate entries pass (L5.9, TE3d and TR8 new), none fails; gates G1 and G3 pass. New
release `69f5cda59fc8`.

| | Count |
|---|---|
| Buildings whose walls were continued down (of 1,135) | 331 |
| … by more than 0.5 m | 91 |
| … by more than 2 m | 16 |
| Largest continuation | 8.84 m |
| Faces added | 914 |
| Trees moved off a wall (of 12,396 kept) | 141 |
| Trees left out for want of room | 10 |
| Paved squares | 80 |
| Pits filled | 47 (328 m²) |

The note in `params.json` counts 49 buildings more than 0.5 m over their ground: that was measured on the
outline alone. The rule also looks 0.5 m outside the outline, which gives the 91 above.

Speed is as before: C2a first view 0.09 s (limit 0.5); C2b panning 91.6 fps (limit 60); X8b 113.1 fps (limit
60); C5 0 requests refused; C6 0 faults. 207 Python tests pass (skirts, `off_walls` and `fill_pits` new).

### 42.4 Not done

- A wall continued down is plain plinth stone, with no door or window. On the 16 buildings continued by more
  than 2 m that is a tall blank base.
- Building 580 (note 2) is the opposite case: ground higher than the base. It is not changed.
- The tree of note 7 now stands 1.5 m in front of the wall; its crown still hangs over the low roof, as a real
  crown would.
- Pits are filled only in OSM pedestrian areas. A pit in a street, a yard or a park is kept.
- Notes 1, 2, 3, 5, 8 and 9 are not worked on. The owner chose the bridges (3, 8, 9) as the next samples; flat
  roofs (5) and the cliff-side cases (1, 2) follow.

### 42.5 Open questions

44, 46, 65, 66, 67 and 69 stand. No new question.

## 43. Bridges: legs for the Red Bridge, arches under the others, a gravel bed on the viaducts (27 November, $0)

Three of the owner's notes of section 42 were about bridges: "where are the legs of the bridge?" (the Red
Bridge), "bridge is floating" (the Béinchen) and "top surface of bridges for train tracks seems wrong" (a railway
viaduct). Only the three railway viaducts had piers and arches; every other bridge was a deck with sides.

### 43.1 Samples and the owner's choices

A few tiles at each note were drawn with trial code, two ways each, and shown on one page.

| Note | Shown | Chosen |
|---|---|---|
| 8, the Red Bridge | A: slanted legs, as built; B: upright piers | A |
| 9, small bridges | A: stone arches on piers; B: plain piers | A |
| 3, the viaduct's deck | A gravel bed and solid parapets | yes |

### 43.2 What was built

- **The bridges' supports are data** (`v2/data/structures/bridges.json`, `scene_structures`). The scene now gives,
  for every bridge that is not a modelled viaduct, what stands under it; layer 6 draws it
  (`geometry.supports_mesh`).
- **Arches.** Ways of one bridge (a road and its footways, two tracks, a way OSM cut in two) share one row of
  arches. Where the deck is more than 1.5 m over the ground for 4 m or more, round stone arches stand under it,
  the span half the height, between 6 and 15 m; where it is lower, its sides go down to the ground. A pier is
  kept off the roads, tracks and paths passing under the bridge where a layout near the rule's span allows it.
- **The Red Bridge.** A red girder under the deck, deeper over the legs, on two pairs of slanted legs whose feet
  stand on the valley's slopes on concrete footings. Steel is drawn without stone joints.
- **The viaducts' deck.** A gravel bed, flecked stone by stone, between solid stone parapets 0.5 m thick under a
  pale coping. A parapet in stone is now drawn as masonry everywhere; only a railing is bars.
- **New gate checks.** V8 to V11 on the data (every bridge way has a viaduct, a frame or a row of arches; no
  stretch standing clear without an arch; arches and piers sound; the Red Bridge's four legs on the ground) and
  L6.4 on the layer (every arch, pier and leg is in the mesh).

![Note 8: the Red Bridge, before and after, at 13:00](img/test_a_notes_red_bridge.jpg)
![The whole Red Bridge on its legs](img/test_a_notes_red_bridge_whole.jpg)
![Note 9: the Béinchen, before and after](img/test_a_notes_beinchen.jpg)
![Note 3: the railway viaduct's deck, before and after](img/test_a_notes_viaduct_deck.jpg)

### 43.3 Results

All 62 stages pass; 305 gate entries pass (V8 to V11 and L6.4 new), none fails; gates G1 and G3 pass. New release
`f9df8484cb16`.

| | Count |
|---|---|
| Bridges given supports (rows of arches or low sides) | 47 |
| … of them standing on arches | 38 |
| Arches | 97 |
| Piers | 57 |
| Piers left standing on a way under their bridge | 1 |
| Bridges on slanted legs | 1 (4 legs) |

The Red Bridge in the data is 357.0 m long (documented 355 m); its feet stand 235.3 m apart and the tops of its
legs 188.2 m apart.

Speed: C2a first view 0.10 s (limit 0.5); C2b panning 81.3 fps (limit 60); X8b 112.4 fps (limit 60); C5 0
requests refused; C6 0 faults. 213 Python tests pass (6 new).

### 43.4 Not done

- The Red Bridge's 234 m between the feet is from memory, and the lean of its legs, the girder's depth and the
  legs' sizes are read off the project's research photos. None is from a source; all are marked as assumptions in
  `bridges.json`.
- OSM does not say what most bridges are made of, so a modern concrete bridge gets stone arches like an old one.
- One pier of a 160 m railway bridge stands on a way passing under it: no layout near the rule's span was free.
- A pier does not know about a building or another bridge under its deck.
- The viaducts' own piers and arches are as before (their arch counts are still assumptions, section 3).
- Notes 1, 2 and 5 (paths and a building on cliffs, flat roofs) are not worked on.

### 43.5 Open questions

44, 46, 65, 66, 67 and 69 stand. No new question.

## 44. Flat roofs: a rim and a surface (28 November, $0)

The owner's note 5 of section 42: "top of flat buildings look dull". A flat roof was one plain colour with paper
grain.

### 44.1 Samples and the owner's choice

One view at the note was drawn three ways with trial code and shown on one page.

| Sample | What it draws | Chosen |
|---|---|---|
| A: rim only | a pale parapet rim round each roof | |
| B: rim and surface | the rim, and a surface by what covers the roof | yes |
| C: B with roof furniture | B, and invented roof lights and plant | |

C would have invented things no source gives; B draws only what the data holds.

### 44.2 What was built

- **The surface, by what covers the roof** (the covering read from the orthophoto, section 36): gravel is flecked
  stone by stone, a grey membrane lies in sheets with a seam every 1.5 m, a planted roof has tufts.
- **The rim.** Round every level part of a flat roof runs a pale parapet rim 0.45 m wide with a dark line inside
  it. The rim follows the roof's own mesh, so a step between two levels has a rim on both. A roof whose mean width
  is under 2.5 m has none (the rim would be most of it), and neither has the top of a dormer or a chimney.
- **Nothing invented**: no roof lights, no plant, no lift houses.
- Code: `art_a.flat_roofs`, `art_a.roof_levels`, `art_a.dots`; colour `buildings.roof_rim`; rule in
  `specs/layer-05-buildings.md`.

![Note 5: flat roofs, before and after, at 13:00](img/test_a_notes_flat_roofs.jpg)

### 44.3 Two failed builds and what they changed

The shadow detector (L5.1/L9.2) compares each material in the photo's shadow with the same material lit beside
it, by the middle tone of its pixels. The first full build failed it on one material of 210, the roof of
building 145: 17.65% apart (limit 5%).

1. **A wrong guess.** The pale rim was taken for the cause (two colours in one material), so the rim became a
   material of its own, class trim, as a wall's stone trim is. That is right in itself and is kept. The second
   build failed with the same number: the guess was not checked on the failing roof before 70 minutes were spent.
2. **The cause.** Building 145 is a planted roof of some 260 pixels inside its edges, 109 of them in shadow. Its
   tufts were whole cells of 0.7 m, each lighter or darker by up to 15%. So few pixels hold only a handful of
   tufts, and the middle tone of a handful is luck.
3. **The fix.** A stone or a tuft is now a round dot covering 40% of its cell, on the roof's own colour. The
   roof's own colour is the larger part of every patch, so it is the middle tone of any patch, however small. On
   the failing roof the two middle tones are now equal. Before the third build the detector was run on the
   buildings layer of all 78 sampled tiles with the new code: 174 materials compared, the worst 1.6% apart.

Gravel had passed with whole cells (its cells are a quarter of a tuft's), but by the same reasoning a small gravel
roof could fail in the whole city, so gravel is dots too.

### 44.4 Results

The third build: all 62 stages pass; 305 gate entries pass, none fails (no new gate); gates G1 and G3 pass. New
release `f5b6ce4662b8`.

| Flat roofs in the test area | Buildings | With a rim |
|---|---|---|
| Grey membrane | 82 | 64 |
| Gravel | 25 | 23 |
| Planted | 5 | 3 |
| All | 112 | 90 |

L5.1/L9.2: 0 of 209 materials over the limit; the worst on the buildings layer is 1.64% apart (limit 5%).

Speed: C2a first view 0.10 s (limit 0.5); C2b panning 91.5 fps (limit 60); X8b 112.0 fps (limit 60); C5 0
requests refused; C6 0 faults. 216 Python tests pass (3 new).

### 44.5 Not done

- The covering is still the photo's reading (section 36): a roof the photo does not read as gravel or planted is a
  grey membrane.
- A level part of a pitched roof (the flat top of a mansard) is not a flat roof: it has no rim and no surface.
- The parapet is drawn, not built: it has no height and casts no shadow.
- Notes 1 and 2 (paths and a building on cliffs) are not built. A trial is on a sample page for the owner
  (section 45).

### 44.6 Open questions

44, 46, 65, 66, 67 and 69 stand. No new question.

## 45. Cliff sides: the ground gives way to the buildings, steps as a clean band (28 November, $0)

The owner's notes 1 and 2 of section 42: "this is totally wrong" (the terrace above the Corniche footbridge) and
"seems wrong, building inside cliff".

### 45.1 The cause

The map is drawn from three surveys that do not agree at the metre: the LiDAR ground, the ACT building models
and the OSM lines of paths. On level streets nobody sees it. On a cliff side every disagreement shows:

- the LiDAR ground ran over buildings (a roof terrace taken for ground; 9 m over the base of a house built
  against the rock), so rock and paving covered their walls;
- a ledge with steps on it was drawn as paving with a ragged border against the rock on both sides;
- doors and shop fronts, laid out from a building's base, opened onto a drop.

### 45.2 Samples, and what the owner said

| Round | Shown | The owner |
|---|---|---|
| 1 | A: buildings stand free of the ground | "Steps samples first" |
| 2 | A; B: A and the steps as a clean band; C: A and the steps left out | sent a crop of A: "do you see these as acceptibles?" |
| 3 | the same three, with the faults of the crop fixed | A and B |

The crop of round 2 showed rock teeth up two buildings' walls, a door over the cliff and the steps ending in a
ragged blob. The samples had been looked at from far only before they were offered. The owner also asked why
every detail takes a round of questions. Since then: one rule of precedence instead of a fix per note, every
rule tried with the real code on six places before the build, and the result looked over zoomed in before it is
shown (45.5).

### 45.3 What was built

One precedence: the buildings are right, the ground gives way to them, and a way is drawn where the ground holds
it.

- **The ground gives way to the buildings** (`terrain.free_buildings`, in `scene_terrain`, so every stage and
  layer sees one ground). Beside a building, a crust of ground left between the building and lower ground, under
  5 m wide and over 1 m high, is taken down: that crust was the rock teeth. Level ground is no crust: a piece of
  8 m² or more that slopes less than 20° is a ledge a house stands on, and stays. Inside an outline the ground is
  never above the ground just outside the nearest wall (evened out over 1 m), and never nearer than 0.5 m under
  the lowest point of the roof surface over it; beside ground taken down under a roof, the ground rises from the
  roof's lowest point at the wall to its own height over 1.5 m, so the step up to higher ground is a steep face
  along the wall, outside the building. Wide ground beside a wall stays (a street uphill of a house). What
  else stands on the ground keeps it: a way's ground, a road's or rail's ground without condition, a paved
  square, the rock over the casemates, and ground that is itself the top over 1,000 m² or more (an earthwork, a
  deck). The rule in full: scene.md, "Terrain".
- **Openings stand on ground** (`facades.on_ground`, `entrances.place`, facades.md rule 36). A window the ground
  covers more than half of is left out. A door or a shop front that would hang more than 1 m over the ground or
  open onto a drop of more than 1.5 m is not placed: the windows stay, and the door goes to a bay or a wall that
  has ground.
- **A tree looks the same from build to build** (`render.tree_keys`). What is random about a tree's look was a
  hash of its place in the list; it is now a hash of its id in the survey. Found in this step: about 30 trees
  near buildings came or went with the new ground, and every one of the 12,400 trees changed its shape.
- **A narrow ledge in a rock face is rock** (`cliffs.ledges`): a strip of bare ground under 6 m wide inside a
  face. A lawn or a garden on a ledge stays. A small stone patch (under 10 m²) in a tall face is rock like the
  face.
- **A path on a face is drawn where the ground holds it** (`render._held`): within its own width, where the
  ground is within 0.35 m of its own height. The steps under the terrace are a straight-edged band.
- **The shadows' height map is level at walls** (`light.level_at_walls`, layer-09-light.md): under a building,
  by a wall, its ground is stored as high as the ground outside that wall, so a roof next to higher ground casts
  no shadow over itself.
- **New gate checks**: TR9 (no ground stands through a roof inside an outline, roof surface by roof surface, but
  for what keeps its ground by the rule), TR10 (no road's or rail's ground was lowered) and F30 (no opening left
  that the rule would leave out).

Three versions of the crust rule were tried with the real code before the first build, and two were dropped:
lowering a 1 m margin round every outline dug a trench along walls on ordinary sloping streets; treating
buildings as solid blocks left the teeth standing.

**The first full build failed, and what it showed.** It took the ground inside every outline down to the
building's base. 58 of 62 stages passed; four checks failed (L4.1, X1, X3d, X7d), and looking the result over
found two more faults that no check had caught, because the shadow checks never ran after the first failure:

| Fault | Where | Cause |
|---|---|---|
| A lane's roadway dug out (L4.1) | Rue du Saint-Esprit | on a lane climbing 13%, the lane's own height was read 1 m too low, and the lane taken for a crust |
| A passage sunk into its house (L4.1) | Rue du Palais de Justice | the ground under the passage went down to the house's base |
| Two tunnels with a bent floor (X1, X3d) | Rue Laurent Menager, a footpath on the Plateau du Saint-Esprit | one mouth on lowered ground, the other not |
| No rock over a casemate (X7d) | gallery n05 on the Bock | a tower's model reaches the cliff's foot; the ground in its outline went down 18 m under the gallery |
| False shadows along eaves | roofs all over the area | the height map stores a roof above its own ground, which now lay in a pit |
| A fort drawn as a house | Fort Obergrünewald | its top is earth and grass with paths; the model under it won, with a flat roof and windows |

243 of the 3,157 ways had changed height by more than 0.3 m. The cause was one: the ground under a building is
read by much more than the picture of that building. The rule was narrowed to what a building needs to be seen
(the crust beside it, no ground over its roof or lapping over its freed walls), and the ground kept for
everything else that stands on it. With it 37 ways change height, all of them paths and steps where a building
now wins; no road, rail, tunnel or passage changes.

**The second full build passed every check, and was still not right.** All 62 stages and 303 gate entries
passed. Screenshots of the whole test area, old release against new (56 views each, trees off: see below), gave
917 places that differ; the largest 84 were looked at, each old beside new. Most were what was meant. Three
kinds of fault were not, and no check had caught them:

| Fault | Where | Cause | Now |
|---|---|---|---|
| A paved terrace with five trees before a house gone, its trees left on long trunks; jagged trenches along house walls | a house on the Corniche side; a row of houses along a street; 3,648 m² of the 6,504 m² taken down as crust | the rule took every narrow strip beside a building for a crust; a real ledge is narrow too | level ground of 8 m² or more is a ledge and stays (the teeth measure 0 to 16% level, the ledges 31 to 89%) |
| Needles of shadow up the rock behind a freed roof | a house under the cliff of the Rham plateau | the ground was taken down under the roof and stood, one cell on, 7 m higher: a step inside one cell, which the shadows' height map cannot follow | the cell next to it goes down too, to the roof's lowest point: the step lies between two measured cells |
| Blank walls where shop fronts had been | upper storeys set back over a lower roof; a house over a sloping street | the door or shop front was left out after the ground-floor windows had made way for it | none is placed without ground, so the windows stay; the door goes where there is ground |

**The third full build, and two more faults.** One check failed, and the check was wrong: the shadow detector
keys a material by building and class, and Neumünster Abbey is one building with walls of two colours (the
rendered wings, the stone church). A real strip of cast shadow on a wing was compared with the lit church wall
beside it, 13% apart. Comparing face by face was tried first and did not part them (the two walls are parallel);
the detector now knows the four buildings whose walls are of two colours by design and compares with the lit
pixels of the nearer colour. Every other material is compared as before. The comparison of the whole area was
taken again (828 places differ from the last release, the largest 96 looked at) and six places at three times
the size, one of them at 09:00 as well. Two faults:

| Fault | Where | Cause | Now |
|---|---|---|---|
| The ground meets a wall in a saw's edge | a round tower on the Chemin de la Corniche | the ground inside an outline was held under the nearest outside cell; on a steep slope along a wall that cell's height jumps from cell to cell | held under the outside ground evened out over 1 m |
| Stripes down the rock behind a freed roof at 09:00 (none at 13:00) | the same house under the Rham plateau | the cut was made cell by cell, so the face followed the grid in stairs; a sun beside it lit every second stair | the face rises by its exact distance from the wall, over 1.5 m |

Both were tried on the real data and drawn at 13:00 and 09:00 before the fourth build.

Two fixes were tried on the real data and dropped before any rebuild: only taking down crusts that touch ground
standing through a roof (the teeth of the owner's crop came back), and crusts under 3 m wide only (the terrace
with the trees still went). Width does not tell a tooth from a ledge; whether one can stand on it does.

The forest made the first comparison useless: 37% of every wooded view differed. About 30 trees had come or gone
and all the others had changed shape with them (above). The comparison was taken again with trees off.

![Notes 1 and 2: the cliff side above the Corniche footbridge, before and after](img/test_a_notes_cliff_side.jpg)
![The owner's crop, before and after](img/test_a_notes_cliff_crop.jpg)

### 45.4 Results

The fourth build: all 62 stages pass; 303 gate entries pass, none fails; gates G1 and G3 pass. New release
`3e4e3e96229c`.

| The ground and the buildings, test area | |
|---|---|
| Buildings with ground lowered in them by more than 0.5 m | 293 |
| The most the ground was lowered in an outline | 18.8 m |
| Ground taken down as a crust beside buildings | 10,435 cells (2,609 m²), the tallest 21.7 m |
| Ground beside a wall taken down to the roof's lowest point | 6,425 cells (1,606 m²) |
| Wide open tops kept (earthworks, decks) | 2, together 5,030 m² |
| TR9: cells standing through a roof that the rule does not keep | 0 |
| TR10: cells of a road's or a rail's ground lowered | 0 |
| F30: openings left that the rule would leave out | 0 |
| F30b: left out for the ground | 5,848 windows, 43 doors, 89 shop fronts |
| F8: buildings with a street-facing wall and no door | 0 |
| Ways whose height changed by more than 0.3 m | 30 of 3,157: 16 paths, 13 steps, 1 path through a passage (0.44 m) |

L5.1/L9.2: 0 of 228 materials over the limit; the worst on the buildings layer is 3.53% apart (limit 5%).

Speed: C2a first view 0.10 s (limit 0.5); C2b panning 91.4 fps (limit 60); X8b 113.7 fps (limit 60); C5 0
requests refused; C6 0 faults. 228 Python tests pass (12 new).

### 45.5 Looked over before showing

Every build of this step was looked over before anything was shown, and each look found faults that no check
had caught (45.3). The fourth build:

- **The whole area against the third build** (56 views, trees off): 67 places differ, 20,685 pixels in all. 60 of
  them were looked at, each old beside new: the saw's edge and the stairs of the cut are gone where they were, and
  nothing else changed but small borders between rock and paving.
- **The whole area against the last release**: 830 places differ. They are the third build's 828, of which the
  largest 96 had been looked at, and the 67 above.
- **At three times the size**, old beside new: the owner's crop, notes 1 and 2, the house under the Rham plateau
  at 13:00 and at 09:00, the terrace with its five trees, two round towers, a house with a garden behind it, the
  Chemin de la Corniche by the Cité judiciaire, two ordinary streets. One wide view with trees on.

What is not right yet, seen in that look:

- **A ragged shadow behind a freed roof in a low sun.** At 09:00 the house under the Rham plateau throws its
  shadow on the face cut behind it, and the shadow's edge stands in spikes about a metre long along the eave; at
  13:00 three marks of a few pixels. The shadows' height map has one height every 0.5 m and the face is nearly
  upright. The third build's stripes down the whole face are gone.
- **Chemin de la Corniche, by the Cité judiciaire's round tower.** A paved link 3 m wide between an upper walk
  and the Corniche is drawn as rock (a strip of bare ground under 6 m inside a face: the rule the owner chose for
  the steps), and the survey's ground rises 2 to 4 m into two inner corners of the building, which shows as three
  points of rock against its wall. The last release had a mound of ground there that stood through the building.
- **A grassy ledge behind a house in a rock face** (5 m by 12 m, no map data classes it) is rock by the same
  rule.

### 45.6 Not done

- The pale rock blobs inside the lawn below the steps are as before.
- A low stone wall along the drop side of the steps and the Corniche was tried and came out in broken pieces: not
  built.
- A house's terrace that the survey took for ground is drawn as the house's roof (the blue building above the
  Corniche, 469 m²; the wings under note 1, 304 m²). If the terrace is a real garden on the roof, the map does not
  show it: no data says so. Above 1,000 m² in one piece the ground stays (the fort, the court).
- 30 paths and steps (of 3,157 ways) lie lower than before where a building now stands over them; the part
  inside the outline is hidden by the building.
- The shadows on a nearly upright face are as coarse as the height map (45.5).
- A small paved landing or link inside a rock face is rock (45.5).
- The windows the ground mostly covers are left out, not moved: the facade is not laid out again from the ground
  line.

### 45.7 Open questions

44, 46, 65, 66, 67 and 69 stand. No new question.


## 46. Twice the detail: the art's pixel is a setting (29 November, $0)

The owner: "resolution of the map is a bit low, can't we do anything about it?" Asked once, with the measured
costs: "Twice the detail".

### 46.1 The cause

The art was drawn at one pixel per map pixel, 12.5 cm. A Retina screen shows a map pixel on four device pixels,
so the viewer enlarged every tile twice and a window's glazing bars, a shutter's slats and a roof's tiling were
one pixel wide or lost. The pixel size was written into the drawing: line widths, tile aprons, the checks'
distances and the viewer's zoom levels all took "a pixel" to be a map pixel.

### 46.2 What was built

One setting: `camera.json` "detail", the number of art pixels across a map pixel (1 the draft, 2 the fine build
and the default; `V2_DETAIL` sets it for one build). Specs: camera.md "Art pixels", conventions.md, tiles-hosting.md.

- **Map pixels and art pixels.** A map pixel stays the unit of places: the scene's positions, the viewer's
  address, labels, notes and a release's extent. A link shows the same place at either detail. An art pixel
  (`camera.art_camera()`, `common.cam()`) is the unit of drawing: every layer tile and what the tile checks
  measure.
- **The same drawing, sharper.** A width meant in metres was already in metres. A line "one pixel wide" is one map
  pixel wide, `common.LINE` art pixels; the tiles' aprons are `2 * LINE`. So the fine build has the draft's line
  weights and is not a thinner-lined drawing.
- **Tiles.** Zoom 0 is the art's full resolution at either detail; the zoom with one pixel per map pixel is
  `common.MAP_Z` (0 in a draft, 1 in a fine build). A release's index keeps the map camera and says its detail;
  the far view starts one level later. The viewer's `levelScale(idx, z) = 2^z / detail` is the only place it
  knows about the detail; a release without the field is a draft.
- **Checks.** Checks that look at the screen, the shadow detector and the vehicle detector work at zoom `MAP_Z`
  in map pixels, so their thresholds mean what they meant. Checks on tiles work at zoom 0 in art pixels
  (checks.md "Pixels in these checks").
- **Landmark cutaways.** The painted interior's inputs are written at the art's detail and a painting says its
  own pixel size; an older painting is enlarged to the art's (`PAINT_EDGE_PX`, `PAINT_STRAY_SHARE`).
- **Draft and fine builds keep their own folders**: the detail is part of every layer stage's key.

### 46.3 What the fine build's first gate found

56 of 62 stages passed. Four checks failed, each traced to its cause:

| Check | What it showed | Cause | Fix |
|---|---|---|---|
| L5.1/L9.2 shadow detector, 1 of 229 materials | a railway 31% darker in the shadow than beside it | ballast and sleepers are two tones; 52 shadowed pixels lay on one, 1,900 lit ones on the other | a railway is compared with the lit pixels of the nearer colour, as a two-coloured wall is |
| K5v labels in a cutaway, 35, 16 and 13 points | labels the check expected hidden were shown | the check script asked the viewer about zoom 0, not the zoom on screen | it asks about the zoom on screen |
| K5b cathedral, 1 pixel | a section pixel with no material behind it | the check's 26 probes in the 1 cm around the point missed material 1 mm away under a steep roof | probes from just behind the face as well, inside the same ball |
| K6b palace, 1 pixel | a pixel of the roof showing the courtyard behind | a real defect, below | `raster.EDGE_PX` |

**Pinholes.** A wall is raised from the footprint and the roof over it is the model's own polygon: the two faces'
common edge is not the same numbers in both, a few thousandths of a pixel apart, and a pixel centre between the
two was on neither face. A detector for single pixels far behind the surface on both sides of them finds 327 in
the test area's buildings, 101 of them gaps of this kind, in the draft too at twice the size; the fine build put
one in a place a check looks at. The rasteriser now closes such a gap (conventions.md "Faces' edges",
`raster.EDGE_PX`). The rule took three forms to get right: 46.4.

### 46.4 A fix that made two defects, and what the gate could not see

The first form of that rule let every face reach 0.01 px past its edges whatever its shape. The full gate then
passed, 62 of 62. Looking over the pictures for the before/after page showed a dotted streak of shadow across a
roof behind the cathedral that the old build did not have.

- **The cause.** The shadow height map is drawn in plan, where a wall is a line as tall as the building. Outside
  a face its depth is its plane's, and 0.01 px outside a face with no width is anywhere in its height range and
  beyond: 1,698 cells along walls stood more than 3 m over their roofs, 294 of them at the map's ceiling of
  76.5 m.
- **The rule, corrected.** Where a face is thinner than a pixel across an edge, the margin is that share of its
  thickness, so the depth a face writes is never more than 0.01 of its own range outside it (unit test: a wall
  in plan beside a roof, and 200 random thin faces).
- **Why every check passed.** L9.0 asks that the released height map is the one the same code draws again. No
  check held the map to the buildings.
- **`check_heightmap`, new in the gate** (`v2/checks/light_checks.py`, L9.7 to L9.10): no cell of a building or
  a structure stands more than the map's unit and 1 cm over the highest corner of the faces over it, no
  structure's underside hangs as much under the lowest, and no height sits at the most the map can store. On
  the faulty map it finds 868 cells, the worst 75.9 m over its faces; on the corrected one none.
- **The Red Bridge.** The new check's underside rule failed on the map as it had always been: 6,911 cells. The
  bridge's deck is 75.2 m over the Alzette and a structure's height was stored in 255 units of 0.25 m, 63.75 m at
  most. Top and underside were both stored there, a deck with no thickness: at 13:00 on 24 June, 449 of 10,400
  points of the valley floor around the bridge had no shadow from it. The unit of each kind of height now
  follows the tallest thing of that kind in the area, in steps of 0.05 m (`light.HeightMap.fit_units`; the test
  area's structures: 0.3 m), and the map's `light.json` says which. The viewer already read the units from
  there. Older than this step; found by the check written for my own mistake.

**The second defect.** The gate on the layers rebuilt with the corrected rule failed on one pixel of 576,532 at
Neumünster Abbey: K5c, the cutaway's roof one centimetre behind the buildings layer's.

- **The cause.** Past its edge a face's plane carries on. A roof's far slope, hidden behind the ridge, ends at
  the ridge like the near one; 0.01 px past the ridge its plane is in front of the roof beyond, and it took the
  pixel. 2,223 roof pixels in the test area were drawn as a slope turned away from the camera, 28 without any
  margin: single pixels, each lit as a face turned the other way.
- **The rule in its third form: the margin closes gaps and changes nothing else.** A gap is a pixel centre inside
  no face with faces within 0.01 px on opposing sides of it; an outline, faces on one side only, is not grown.
  The gap's pixel goes to the face in front where the faces are, at the centre's mirror image inside them, and
  only if the pixel is empty or held by something clearly behind. A face thinner than a pixel is one side of a
  gap but takes the pixel only within that share of the margin (the height map's walls, above). Unit tests: a
  hidden slope past a ridge, an outline, a gap beside a hidden face, a gap beside a hair-thin face, a gap in
  front of a far building.
- **Measured.** On 64 tiles round the abbey, 6.5 million building pixels, the layer differs from one drawn with
  no margin at all in 10 pixels, each a gap closed in front of something 0.7 to 22 m behind; relief and transport
  not at all; structures in 3. In the whole test area 25 roof pixels are drawn as a slope turned away (28 with
  no margin), and the detector's count is 226 (327 with no margin, 233 with the second form).
- **What stays open: the 226.** None is a gap under 0.02 px. 137 lie in slits the model itself has, between
  0.02 and 1.6 px wide (1 mm to 10 cm on the ground, half of them over 4 cm): a roof ending short of the next
  face. 79 have the surface's faces on one side only within a pixel, a notch one pixel wide. 10 were not
  placed. Each shows what is behind it in one pixel. Closing them is a repair of the model, not of the
  drawing, and is not done here.
- **K5c itself.** Both depths are stored in whole centimetres and the check asked for "more than 1.0 cm": of two
  pixels one step apart, one counted and one did not, as the two sums rounded. It now allows for the rounding
  (a thousandth of a millimetre); the limit is unchanged.
- **No new check.** K5c found it. A count of roof pixels turned away cannot be a gate at zero (28 are the
  model's own), so the rule is held by its unit tests.

### 46.5 Results

| | Draft (detail 1) | Fine (detail 2) |
|---|---|---|
| Art pixel | 12.5 cm | 6.25 cm |
| Drawing the layers, test area | 13 min | 38 min |
| The gate's checks | 55 min | 84 min |
| Files in a release | 8,311 | 26,406 |
| A release on disk | 609 MB | 1.6 GB |
| Gate G3 | 63 of 63 | 63 of 63 |
| Panning, all layers on (C2b, limit 60 fps) | 91.2 fps | 91.6 fps |
| Panning in tunnel view (X8b, limit 60 fps) | 112.9 fps | 115.7 fps |

Unit tests: 238 Python at either detail, 38 of the viewer.

On the first fine gate the tunnel view's panning measured 12.4 fps against 113 to 118 before, with the cost of a
frame unchanged at 0.5 ms. The owner's own browser tab was showing the map at the time. With nothing else on the
GPU it measures as in the table.

![Before and after at 13:00, three of the six places looked over, enlarged three times](img/test_fine_detail.jpg)

### 46.6 Looked over before showing

Six places at a Retina screen's density, 13:00 on 24 June, each cropped and enlarged three times, old release
against new: behind the cathedral, the Grand Ducal Palace, Neumünster Abbey, a house by the Alzette in the
Grund, a long roof south of the valley and a row of houses east of the Alzette. Windows have glazing bars and
shutters have slats where they were smudges, roofs show their tiling, tree crowns keep the same outlines. Every
layer is drawn at the fine size: the change of colour between neighbouring pixels inside a 2 x 2 block, over
that between blocks, is 0.87 to 1.08 in all six colour layers (0 would be a draft enlarged). The streak of 46.4
was found in this pass, and is gone in the builds after it. The Red Bridge's shadow lies across the valley floor
at Pfaffenthal. The pictures here are from the fourth and final build; against the third's they differ in
shadow edges by a pixel, in where the vehicles are, and in specks that are gone.

Still to be seen:

- **Shadow edges are as coarse as before.** The shadow height map has one height every 0.5 m. Against the finer
  art the steps of a shadow's edge stand out more, and inside tree crowns they show as small teeth.
- **The cathedral's painted interior** is its old painting enlarged: softer than the art around it, and one stray
  pixel keeps the placeholder's colour.

### 46.7 Not done

- A finer shadow height map, or smoothing of shadow edges in the viewer.
- A new painting of the cathedral's interior at the fine size (a paid run).
- The whole city. The laptop's disk has 12 GB free; a rough estimate for the whole city is 15 GB as a draft and
  60 GB fine. Old builds of the test area hold about 50 GB and are deleted only with the owner's word.
- A building taller than 76.5 m gets a coarser unit by the same rule as the bridge; none stands in the test area,
  so that side of the rule has run in a unit test only.
- `?z=0` in the viewer's address is a magnification of nothing and the page does not load; the viewer does not
  refuse it. As before this step.

### 46.8 Open questions

44, 46, 65, 66, 67 and 69 stand. No new question.

## 47. A fast map: shadows are kept, one tile set in place of seven (30 November, $0)

The owner, on the fine map: "better, now the performance of the map is really bad and it's resource intensive,
the rio map loads in an instant but this one take long time to load".

### 47.1 What was measured

The view the owner was given, on a laptop's screen: 1440 x 900 at two device pixels a pixel, one map pixel to two
of the screen's, so 2880 x 1800 pixels of the fine build pixel for pixel. On the build machine (Apple M2 Pro),
from the local server:

- **A frame cost 29 to 44 ms** with the GPU's work counted, so the map ran at about 26 frames a second with
  nothing moving but the vehicles. 24 ms of it was the cast shadows: 110 steps through the height map for each of
  5.2 million pixels, every frame, for shadows that had not moved. The gate's own speed check (C2b, 91 fps) did
  not see it: it runs on 1600 x 1000 pixels, a third as many.
- **The first view asked for 642 files and 66 MB**: seven layers a tile, three files a layer, and every coarser
  zoom of every tile as a stand-in while it loaded. The tiles' textures took 484 MB on the GPU; the viewer kept up
  to 900 tiles whatever their size, 2 GB after some panning.
- The labels were placed again at every frame, and on the live clock the sun was moved every frame.

A fine build shows four times the tiles of a draft on the same screen, so twice the detail (section 46) made the
load four times heavier. The frame's cost was the same before it.

### 47.2 What was built

One rule: what does not change with the frame is not made again with it.

- **Shadows are kept** (compositor.md 8). A shadow pass holds, for every pixel of the map, the step of the march
  at which the thing casting a shadow on it was met, with the pixel's depth and normal. A pixel that shows the
  same surface as in the last frame keeps its value; only new pixels are marched. A drag moves the view by whole
  pixels, so its kept values are the march's own. While the scale changes the values are taken from the nearest
  pixel, and the whole frame is marched once when the view has rested for 0.15 s. Vehicles are marched in the
  light pass, as before.
- **The merged set at every zoom** (tiles-hosting.md). The far zooms already drew one tile set merged from the
  seven layers; it is now made at every zoom and drawn whenever every layer is on and no cutaway is. A layer
  switched off, a cutaway and the layer checks still draw the layers themselves, which stay in the release. Near
  zooms are lossless, because the layers they stand in for are.
- **Coarse first.** A view asks for its own tiles and one stand-in three zooms coarser, which is loaded first.
- **The tile cache** is bounded by megabytes of texture (384 MB), not by a count of tiles.
- The labels are placed when what they depend on changes; on the live clock the sun is placed every ten seconds;
  a frame that only the vehicles ask for is drawn at most sixty times a second.

### 47.3 What making the two frames the same found

Check C9 compares the frame drawn from the merged set with the frame drawn from the layers, in the frame itself
and in its depth, normals, layers and classes, shadows and colours. The far zooms had never been compared this
way. It found, and the merge now follows the viewer's own rules for each:

- **Classes over 15 were cut down to 15** (the class byte held layer x 16 + class; layer 5 has classes up to 23).
  29,203 pixels of the test view. The byte is now layer x 32 + class, and the merge refuses a class that does not
  fit.
- **Normals came back a step off in 526 pixels**: they were decoded and encoded again. They are now written as
  the layer's tile holds them.
- **The relief**: the viewer draws a wall face of the relief as a surface where it is not behind the ground,
  multiplies any other relief pixel onto the ground under it, and onto the paper where there is no ground. The
  merge treated only class 3 as a wall and dropped relief with no ground under it. 510 pixels of the view of the
  palace.
- **One pixel in 5.2 million** kept a wrong shadow after the switch from one set to the other: a coarse stand-in
  tile had given it the same depth with another normal, and the march starts off the surface along the normal.
  A kept value is now tied to the depth and the normal.

### 47.4 Results

A laptop's screen (1440 x 900 at two device pixels a pixel, 5.18 million pixels), the Grund at 13:00, the fine
build, on the build machine from the local server. "Before" is release `a7f672c7cab1` with the viewer of section
46, measured by hand; "now" is the gate's own checks on release `55a5f5d98a09`.

| | Before | Now | Check |
|---|---|---|---|
| Tile files for the first view | 633 | 96 | C10, limit 130 |
| Their megabytes | 49 | 17.3 | C10b, limit 24 |
| First whole view | 1.4 s | 0.24 s | C10c |
| Requests for the page's data in all | 642, 66 MB | 105, 35 MB | by hand |
| Tile textures on the GPU | 484 MB | 61 MB, 88 MB after panning | C8b |
| A frame at rest, GPU counted | 29 to 44 ms | 6.4 ms | C8, limit 16.7 |
| A frame of a drag | the same | 4.4 ms | C8 |
| A frame of a zoom | the same | 8.3 ms | C8b |
| A frame with every pixel marched | | 29.2 ms | C8b |
| Kept shadows against marched, at rest, after a drag, after a zoom | | 0 pixels | C7 |
| The same while a zoom moves | | 904 of 5.18 million | C7b |
| The merged set's frame against the layers' | | 0 pixels | C9 |
| Panning, all layers on, 1600 x 1000 (limit 60 fps) | 91.6 fps | 119.9 fps | C2b |
| Panning in tunnel view (limit 60 fps) | 115.7 fps | 119.9 fps | X8b |

The frame rates of the last two rows are the screen's own limit of 120.

| | Draft (detail 1) | Fine (detail 2) |
|---|---|---|
| Drawing the layers, test area | 15 min (the merge is 1.5 of them) | 43 min (the merge is 5 of them) |
| The gate's checks | 58 min | 86 min |
| The merged set | 186 MB, 1,006 files | 564 MB, 3,586 files |
| Files in a release | 9,211 | 29,886 |
| A release on disk | 781 MB | 2.2 GB |
| Gate G3 | 63 of 63 | 63 of 63 |
| C8, a frame at rest and of a drag | 5.1 and 4.2 ms | 6.4 and 4.4 ms |
| C10, files and megabytes of the first view | 31 and 7.5 | 96 and 17.3 |

Unit tests: 242 Python at either detail, 39 of the viewer.

### 47.5 Looked over before showing

- **The frame is the same by count, not by eye**: C9 holds the merged set's frame to the layers' own in six
  buffers at the Grund, and C7 holds kept shadows to marched ones. Both are zero in the gate. By hand the same
  comparison was zero at four views.
- **Against the pictures of section 46** (taken before this step, 1400 x 900): 39, 6 and 4 pixels of 1.26 million
  differ at the Grund, the cathedral and the palace, each a single pixel at a shadow's edge fallen on the other
  side. Two pictures taken now agree with each other exactly. Traced: they are the pixels where the shadow pass's
  march and the light pass's own give different answers (39 of 1.26 million there, 112 of 5.18 million on the
  laptop's screen), with the same source, the same inputs and every pixel marched. With the shadow pass switched
  off the picture is the old one to the pixel. The march is compiled twice, once in each program, and its
  coordinates are metres from the map's origin in 32-bit numbers, a step of about 0.3 mm at 5 km: a ray that
  passes that close to the top of a wall or a crown falls on one side in one program and on the other in the
  other. Neither is the truer; both are inside what the shadow check allows against the reference (V3).
  C7 does not see it: it compares kept values with marched ones inside the shadow pass.
- **The map itself** on the new release, at four zooms from the whole area down to twice life size at the Grund,
  each looked over whole and cropped: no seam between tiles, no tile missing, no patch of coarser stand-in left
  behind, shadows whole and in place after loading, labels where they were.
- **The whole of the viewer's checks** ran clean on it: no error in the console, a layer switched off, night, the
  seasons, labels and notes all as before.
- **A frame at rest read 13.4 ms on the draft's first gate** against 6.3 on the fine's, with the shadows kept in
  every frame. The 21 frames timed were the first after the load, while the page still took in what arrived
  last; by hand the same frames are 4 to 6 ms with single frames up to 13. The check now lets 21 frames pass
  before it times 21. Changing the script did not make its stage run again: `check_viewer` and `check_vehicles`
  were keyed on the viewer's sources and not on the scripts they run (`viewer_checks.mjs`, `shot.mjs`,
  `audit.ts`). They are now, as the tunnel and cutaway checks already were.
- **Drift.** A long move by parts of a pixel before the view rests leaves 306 to 16,095 of 5.18 million shadow
  pixels a step off until it rests; at rest they are marched again and are exact. No refresh on a timer was
  added.

### 47.6 Not done

- **The shadow height map is one file for the whole area**, 14.5 MB for the test area, loaded after the first
  view. For the whole city it has to be cut into tiles.
- **A tile's depth and normals are 0.33 MB**, two thirds of what a view loads (11.4 of 17.3 MB). A map of plain pictures loads
  about a third of what this one does for the same screen; that is the price of light computed in the browser. A
  closer coding of the depth is possible and was not tried.
- With vehicles moving the whole frame is drawn again, sixty times a second, at about 5 ms each on this screen.
- A phone was not measured.

### 47.7 Open questions

44, 46, 65, 66, 67 and 69 stand. No new question.

## 48. Trees off the cliffs, smooth shadows, the vehicles' models, events (30 November, $0)

The owner, on the fast map: "I really like the trees and effect that they have in isometric map"; "where is the
feedback tool?"; "there are trees in places they should not be for example cliffs" (a picture: trunks standing up
a rock face over the railway); "shadows are not smooth" (a picture: a roof's shadow with teeth along its edge and
a comb at its corner); "add the car, bus, train, trams to the test area (the good ones)"; "add events (christmas
market and other things that is applicable to test are)"; and, while the events were being made, "look at the
picture of the same day on that location fo refrences".

### 48.1 Trees

A rule of 25 November already took trunks off the faces of cliffs, but a face was the cliff cells alone (60
degrees and a drop of 2.5 m), and a tree with no ground above it within reach was put at the face's foot, its
trunk then standing up the whole face. What is drawn as rock is wider than the cliff cells: the steep cells beside
them and the small gaps between them too (`cliffs.rock_zone`). 1,126 of the test area's 12,400 trees stood on
drawn rock.

- A face is now what is drawn as rock, and the cells that touch it (`trees.face_zone`).
- A tree on a face goes to the nearest ground off it that is not lower, within its crown's reach; with none, it is
  left out. None goes to a face's foot.
- Check TE13 asks the same of the scene.

Trees: 12,400 before, 11,943 now. 456 are left out on faces, 1,238 stand on the nearest ground above
(484 before). Their look is not touched.

### 48.2 Shadows

The teeth and the comb had two causes, and a third thing looks like them and is not one.

- **Whole cells.** The shadow height map (0.5 m cells) held a cell as all building or none. Read between the
  cells' centres, a wall askew to the grid came out as a wavy line a quarter of a cell either way, which the
  shadow threw on the ground as teeth half a metre long. The map now stores how much of each cell a building or a
  structure covers (counted on 4 x 4 points a cell, kept in 15 steps, four bits each in a byte that was free), and
  the edge is where the four cells around a point are half covered. A wall's line is read to 6 cm (unit test).
- **Crowns.** A tree's crown has no cover; its cells just past the rim now hold its top and bottom carried on
  outwards, the bottom over the top, so the crown ends where the two meet. My first way of carrying them on grew
  without end, and a crown one cell wide lost its middle: a hole in a young tree's shadow, seen in the first
  pictures and gone in the next build.
- **The march.** Its steps grow by 5.5% a step, and a ray could pass through the top of a wall between two of
  them: the far edge of a shadow came and went with the distance to what cast it. An interval between two steps is
  now read at 12 points when the column at either end holds something between the ray's two heights there.
  Measured on 5.18 million pixels at three views, against 16 points with the edges closed in on: one step leaves
  7,400 to 13,900 pixels on the wrong side, 6 points 900 to 1,500, 12 points 400 to 650. Closing in on where a
  building begins (tried, in the viewer only) gained 100 to 300 pixels at 6 points and was taken out.
- **Its cost.** I wrote here first that a frame marched whole cost the same. It does not: the gate's first run
  read 49 ms for it on the laptop's screen against 29 in section 47. Timed by turns on a quiet machine (the first
  timings were taken while the laptop indexed its disk and were worth nothing): 35 ms with no interval read, 51
  with them, and of the 16 ms about half was not the reading at all but asking, at every step of every ray,
  whether the column of the step before could be in the way, with that column carried along. Of that column only
  a crown's or a deck's underside can be (its ground and its building were under the ray there, and the ray
  rises), so the march now carries that one height: 41 ms in the gate, and the same shadows to the pixel at five
  views. So a frame marched whole costs 12 ms more than before this step, for the finer far edges. It is marched
  whole when the hour moves and once after a zoom rests; since section 47 every other frame keeps its shadows.
- **Not a cause: the art's own pixels.** A shadow is taken for each pixel of the art (12.5 cm in a draft, 6.25 cm
  in the fine build), so at three or four times life size its edge is a staircase of the art's pixels, as every
  edge in the picture is. That stays.

The viewer's shader and the reference (`light.py`) do the same, step for step, as before.

### 48.3 Vehicles

v2 drew every vehicle as one box. The good ones are v1's: a body, a glass band, a roof, wheels and lamps, a
handful of boxes each, which v1 drew into sprites at 32 headings with a painted shadow. They are now kept as what
they are, meshes (`v2/layers/models.py`, stage `layer_models`), and the viewer draws them into the same buffers
as the tiles: a face has its paint, its normal and its part's class, and the hour's light does the rest. No
shadow and no shading is painted into them.

- Twelve kinds: car (eight colours), van (three), bus (two liveries), police, ambulance, fire engine, the tram's
  end and middle sections, the train's driving car, coach and locomotive, and a cabin for the funicular (new, not
  v1's). One mesh serves every colour of a kind.
- Each is stretched along its length to the size the simulation moves it by; a unit test holds the two lists of
  sizes to each other, and the viewer reports a release whose models differ.
- Lamps and the lit windows of trams and trains shine once the sun is under 6 degrees.
- A model gets an ink outline against whatever is behind it. A car is lower than the depth the map's silhouettes
  ask for and had none.
- **Buses.** Of 142 road vehicles in the test area at 13:00, none was a bus: v1's simulation makes one vehicle in
  twenty on a main road a bus. It is one in ten now.
- **Across the lane for a frame.** Where a street is drawn as two roads that meet on a bend, the lanes' ends lie
  side by side a few centimetres apart, and the simulation's move from one to the other is a chord that points
  along the road, back along it or across it. A vehicle whose centre was on that chord took its direction: 317 of
  the 597,646 vehicle samples of a simulated day were turned by more than 0.2 radians for that frame, 307 of them
  by more than one. It was there before this step (the same move is in v1's simulation; not measured there). A
  vehicle on such a move now turns from the one lane's direction to the other's (unit test: a car faces the way
  it drives over a joint).

Not done: buses on their own lines and timetable (they come from the road simulation, as in v1; trams and trains
run to the timetable); the funicular has no timetable in the data and does not run; a vehicle casts no shadow.

### 48.4 Events

Layer 13 as its spec had it (objects on the ground, never patches of the map), made by code.

- **Which.** Of v1's 24 researched events, those with a place in the test area and something that stands: the
  Christmas market and the Octave fair on Place Guillaume II, the Eimaischen on the Marche-aux-Poissons, the Fete
  de la Musique's stages, the Blues'n Jazz Rallye's stage on the abbey's forecourt, the abbey's Halloween weekend.
  Place d'Armes and Place de la Constitution lie across the test area's western edge.
- **From pictures.** Photographs of each event at its place were looked at before its objects were drawn, and
  v1's own pictures of them: the Christmas market's dark wooden chalets with fir garlands and warm lights and its
  tall fir; the Octave fair's painted stalls under striped awnings, its white marquee and its roundabout; the
  white market tents of the Eimaischen; the black roofed stages with their lit screens.
- **Objects.** Nine models: chalet, market tent, fair stall (five colours), marquee, fir, roundabout, gate, stage,
  pumpkin. Lamps are parts of a class the viewer lights at dusk.
- **Where.** Layouts are written by hand from the squares' plans (`v2/data/events/events.json`): rows, rings,
  single objects. The build leaves out what cannot stand: in a building, on anything else the map draws standing
  (read from the shadow height map), on a trunk, in water, on a slope, in another object. A single object may be
  put on the nearest ground that holds it.
- **When.** By v1's rules (Easter, Advent, a weekday of a month), on the map's day; or picked in the panel, which
  takes the event's season and hour. On 30 November the live map shows the Christmas market by itself: Winterlights
  runs from 20 November 2026 to 3 January 2027.

Found on the way, in the pictures:

- A row of chalets ran through the car park's lift on Place Guillaume II: the buildings' outlines do not hold
  everything that stands. Hence the height map's cells.
- The lamps were 12 cm and did not show at dusk. They are 24 cm.
- A stage seen from 30 degrees up was a black box: its roof hid its screen. The deck is shallower and the roof
  higher, and a stage's front is turned to the south-east, towards the map's eye.
- Every fair stall was yellow: the rule that picked a colour always picked the first.

Not done: what moves or flares (National Day's fireworks and torches, the marathon's runners, New Year's
sparkles); lights strung across lanes and in trees; a crowd (the brief: no people); the objects cast no shadow.

### 48.5 The review tool

It was there and could not be found: review notes are behind `?review` in the address. The panel now has a link
that opens the view with it; a right-click or Alt-click on a place then takes a note.

### 48.6 Results

Both builds pass the whole gate, 66 of 66 stages: the draft as release `87936ea7c42c`, the fine build as
`7e1dd6402860`. The frames are of a laptop's screen (1440 x 900 at two device pixels a pixel, 5.18 million
pixels), the Grund at 13:00, as in section 47; "before" is that section's fine build.

| | Before | Draft | Fine | Check |
|---|---|---|---|---|
| Trees; left out on faces; put on the ground above | 12,400; 0; 484 | 11,943; 456; 1,238 | the same | TE13b |
| Trunks on drawn rock or on a cell that touches it | 1,126 | 0 | 0 | TE13 |
| Height map cells with a building or structure and no cover | | 0 | 0 | L9.11 |
| Cells partly covered by a building, by a structure; of a crown's rim | | 91,809; 16,980; 348,111 | the same | L9.11a |
| Shadows against the reference at 10:00, 13:00, 16:00 (limit 0.97) | 0.9928, 0.9982, 0.9894 | 0.9922, 0.9984, 0.9885 | 0.9928, 0.9985, 0.9899 | V3 |
| Kept shadows against marched, at rest, after a drag, after a zoom | 0 pixels | 0 | 0 | C7 |
| A frame at rest, GPU counted (limit 16.7 ms) | 6.4 ms | 6.2 | 6.9 | C8 |
| A frame of a drag; of a zoom | 4.4; 8.3 ms | 4.7; 8.2 | 5.0; 7.8 | C8b |
| A frame with every pixel marched | 29.2 ms | 41.7 | 40.9 | C8b |
| Panning, all layers on, vehicles moving (limit 60 fps) | 119.9 fps | 119.7 | 120.1 | C2b |
| First view: tile files, megabytes, seconds | 96, 17.3, 0.24 | 31, 7.5, 0.11 | 96, 17.3, 0.23 | C10 |
| Models, vertices | | 21; 18,036 | the same | M4 |
| Pixels of a model's glass or lamps in the first view (a box has none) | | 77 | 82 | C11 |
| Events whose objects are not in the frame when picked | | 0 of 6 | 0 of 6 | C12 |
| Pixels of an event left with the events switched off | | 0 | 0 | C13 |
| Events on a day of none (12 August) | | 0 | 0 | C14 |
| Vehicles in a tunnel outside its tube, a simulated day (5,728 samples) | 0 | 0 | 0 | X3d |
| Colours written into layer code | 0 | 0 | 0 | P-1 |

Objects standing, by event: Christmas market 51, Octave fair 30, Eimaischen 25, Fete de la Musique 3, Blues'n
Jazz Rallye 3, Halloween 15. Left out because they could not stand: 34, of them 22 of the Eimaischen's tents on
something the map draws standing on the Marche-aux-Poissons (L13.2d lists them by reason).

| | Draft (detail 1) | Fine (detail 2) |
|---|---|---|
| Drawing the layers, test area | 16 min | 44 min |
| The gate's checks | 62 min | 91 min |
| A release | 778 MB, 9,214 files | 2.2 GB, 29,881 files |

Unit tests: 254 in Python at both details, 47 in the viewer.

### 48.7 Looked over before showing

- **Each event at its place**, by day and at dusk, whole and cropped at three times: the Christmas market (rows
  of chalets round the square, the fir, lights at dusk), the Octave fair (stalls in five colours, marquee,
  roundabout), the Eimaischen's tents, the three stages, the pumpkins at the abbey. What was wrong in the first
  pictures is listed in 48.4.
- **Each kind of vehicle** found in the running map and cropped: cars in their colours, a van, a police car, a
  bus, a tram's end and middle sections, a train's driving car, coach and locomotive. The first pictures had no
  outline round a car and no bus anywhere (48.3).
- **The cliff of the owner's picture**, before and after: the trunks that stood up the face over the railway are
  gone, and trees stand along its top.
- **Shadows**, the mask before and after at three views and the roof of the owner's picture at four times: the
  teeth along the edge and the comb at the corner are gone; what is left are steps of the art's own pixels. A
  young tree's shadow had a hole in the first build (48.2).
- **The fine build**, after its gate: the Christmas market on Place Guillaume II on 30 November's own date at
  night, on 5 December at dusk and at 13:00 at four times life size, and the gate's picture of a train on the
  Pulvermuhl viaduct. From 1 December the trees take the winter tone of the seasons layer, which is near black at
  night beside the market's lights. That is not of this step: bare winter trees are a step of their own (the
  owner's choice B).
- **The gate's first run on the draft failed three checks**, each for a cause of its own:
  - P-1, colours written into layer code: the models' paints were. They are in `palette.json` now, 42 under
    `vehicles` and 27 under `events`; the models came out byte for byte the same.
  - X3d, a vehicle in a tunnel outside its tube's outline: one bus, in the René Konen tunnel, at one sample of the
    day, standing across its lane (48.3, "Across the lane for a frame"). A 12 m bus turned across a tube
    shows outside it; the check had passed until buses became twice as many.
  - C12, an event's objects in the frame when it is picked: the check looked at the middle of an event's objects,
    and the Blues'n Jazz Rallye's three stages stand in three places with nothing between them. It looks at the
    object nearest the middle now.

### 48.8 Open questions

44, 46, 65, 66, 67 and 69 stand. No new question.

## 49. Timetables, lights, shadows from everything, moving water, bare trees, events that flare, construction sites (1 December, $0)

The owner, on the map of section 48, in eleven points: "do the actuall timetables of trams, buses, and trains";
"shadows should cast on everything"; "do all the not done"; "trees in winter and end of automn does not have
leaves"; "when trees goes into ground can be better"; "cars and other vehicle have lights"; "strees lights are not
good"; "I saw cars going into each other"; "construction sites and work, can we add that?"; "water effect and
current?"; and four new notes on the map. Each point is one rule in the code, not a fix at the place it was seen.
Everything was done on the laptop.

### 49.1 No vehicle drives into another (point 8)

Measured first: in a simulated rush hour the drawn vehicles' boxes overlapped for 339 s, 1.67 s per vehicle-hour.
The causes were in the lanes, not in the following: a street's lane count was read from the wrong field; lanes of
two streets side by side, and lanes beside tram rails, lay on top of each other; joins of a street's pieces
offset its lanes sideways; a vehicle planned one junction ahead only; trams and cars did not know of each other.

- A street's pieces are joined into one before its lanes are laid; lanes come from the map's tag.
- One rule, `spread`, keeps every lane 2.9 m from rails and from other streets' lanes running beside it, moving a
  whole direction together and easing the shift in over 8 m of way for each metre.
- A vehicle plans its way 60 m ahead and never enters a junction or a crossing it cannot leave; level crossings
  close for trams.
- A street narrower than 4.2 m is driven one way.
- A lane that leaves the drawn area is a way out (cars turned back at the area's edge and stood in each other).

A whole simulated weekday now: 392 s of overlap in 3,104 vehicle-hours, 0.126 s per vehicle-hour (gate L12.5:
at most 0.25). Vehicles taken off because they were stuck: 144 in the area in the day, 6.0 an hour (L12.8: at
most 10). How the last causes were found is in 49.10. Still to see: a bus turning in a junction 4 m wide sweeps the corner.

### 49.2 The real timetables (points 1 and 3)

Trains and trams already ran by the timetable. Now the buses do, and the funicular runs.

- Buses: 200 ways of about 80 lines through the area, 3,550 weekday trips, matched to the streets a bus may
  drive. A bus is a vehicle of the traffic: it keeps its distance, waits at a stop until its time, and is put on
  the street when its trip enters the area. Of 5,272 put on the streets in a simulated weekday, 1 was missed, none
  left a stop early, half were within 0.1 s of their time and nine in ten within 23.6 s (gates L12.6, L12.7).
- Trains and trams keep to their own track: both directions had been drawn on one track where the map has two.
  41 of the 42 tagged tracks are driven on the right.
- The funicular: the operator publishes no timetable, since it runs on demand. Its cabins run 63 s and wait 140 s,
  as the operator states; the second line runs at assumed peak hours (assumption, in `params.json`).
- 9 bus lines have a break inside the area, mostly line 19 through pedestrian streets where the map gives a bus
  no way.

### 49.3 Lights (points 6 and 7)

- Vehicles: headlamps, tail lamps and the blue lamps of police, ambulance and fire engine are lit from dusk and
  light the road before and behind them.
- Street lamps were points of light in the air. They are now things that stand in the street: 968 in the test
  area, 108 where the map has one and 860 by rule (along the streets, by their class, never in a carriageway, a
  building or water): 680 lanterns on posts, 221 tall masts with an arm over the street, 67 lanterns on brackets on
  walls. Each lights the ground round it from dusk. Checks LP1 to LP5.
- A lamp's light casts no shadow.

### 49.4 Shadows on and from everything (points 2 and 3)

Vehicles, an event's objects, the lamps and the construction sites' objects cast shadows on the ground and on
each other, and the shadows of buildings and trees fall on them (a second pass in the viewer; check C15).

### 49.5 Moving water (point 10)

The river flows the way the map's river lines run, faster in the middle than at the banks, with white water
under the 4 weirs. The flow is a field of 49,094 water cells of 1 m made at build time; the viewer moves the
water's pattern along it. No wave is drawn into the tiles. Check C17.

### 49.6 Trees (points 4 and 5)

- From 15 November to 31 March deciduous trees are bare: trunk, boughs and twigs, drawn by the same code (a
  second tile set). Conifers keep their needles. Checks TB1 to TB3.
- Every trunk now has a foot that widens into the ground and a patch of earth round it.
- In the leafless months no crown casts a shadow; boughs do not yet cast theirs.

### 49.7 Events that flare and move, and the Knuedler's Christmas (point 3, note 12)

- Place Guillaume II in the Christmas season is not a market of chalets. By the city's page for 2026 it is the
  children's site: a ride of flying reindeer, a giant slide, trampolines, the advent-calendar house, and from 19
  December a village of chalets. It is drawn as that.
- Lights hang in the trees round the square (488) from dusk.
- National Day's eve, 22 June: the torchlight procession walks Côte d'Eich and Rue du Fossé to Place Guillaume II
  and Place Clairefontaine from 21:30 (torches only: the map has no people); fireworks at 23:00 for 17 minutes
  towards the Pont Adolphe.
- The Schueberfouer's last evening: fireworks at 22:00 from the Red Bridge.
- Not drawn, by what is known: New Year (the city holds no display and bans private fireworks); the marathon's
  runners (people).
- Place d'Armes (50 m outside the test area) and Place de la Constitution (236 m outside) are not laid out. What
  stands there is recorded, and the big wheel and the pyramid are made as models.

### 49.8 The notes on the map (point 11)

| Note | What it was | The rule now |
|---|---|---|
| 10 "this is floating bridge?" | A footway at the Bock that the map tags as a bridge, lying on the ground, drawn as a deck over the grass, a trunk through it | A bridge whose ground has nothing to span and whose deck the surface model does not show is a way on the ground (1 of the area's 70 bridges). No trunk stands on a way: 604 trunks were put beside the way they stood on, 132 left out for want of room |
| 11 Montée de Clausen "not good" | The road sank 5 m into a 45 m gap and climbed out: a span the map does not tag, cut out of the terrain model | A ground road over such a gap, where the surface model shows the road across it, is driven at the surface (1 in the area) |
| 12 the Christmas market | See 49.7 | |
| 13 "building on the road" | The gate tower over the Rue du Rham stood on the street as a block | A way through a building has a gateway in the walls it crosses: 42 gateways on 23 buildings |

### 49.9 Construction sites (point 9)

The map knows 3 sites in the test area (59 in the commune). It says where they are and sometimes what is built,
not what stands there, so each is drawn by one simple rule: a fence along its outline, and inside it, by its
size, a cabin, an excavator, a heap of earth and pallets; a tower crane where a building is being built on 800
m² or more. Checks L13.5, L13.5a. Road works are not in the data.

### 49.10 What the full gate found, and the rules that came of it

The whole gate was run four times on the draft build before it passed. What it found, each a cause and not a
detail:

- **A street over a tunnel was "beside" it.** The rule that keeps lanes 2.9 m apart did not know heights: the
  Boulevard Jean Ulveling, over the Tunnel René Konen, was driven 2 m off its carriageway (2,356 of the 3,318 car
  samples off the drawn road). Beside now means on the same level, and a lane moves over no further than its own
  carriageway's edge. The tunnel under it had been jammed all day by the same fault; it flows now.
- **Making way for a siren, through the next lane.** With the jam gone the overlap showed where it really was: in
  a simulated morning 272 of 385 seconds on the Pont Viaduc, where a car in the middle lane of three pulled over
  "to the kerb" through the cars on its right. A vehicle now moves over only into room that is free; a corridor
  is made only where every vehicle beside it can leave the siren its width; a siren pulls out onto the oncoming
  lane only when that lane is clear beside its whole length. The Pont Viaduc's four lanes (three and a bus lane
  the other way) share its width evenly; they had lain 2.2 m, 3.2 m and 2.2 m apart. The same morning after: 63
  seconds.
- **A vehicle lies along its way.** The funicular's cabin, 14 m long and drawn level, went through the roof of
  its tunnel. Every vehicle now rises along its heading as its road or track does, its uprights upright. A bus on
  a ramp of one in ten had stood 0.6 m into the road at one end.
- **The tunnel view and the landmark views knew nothing of the lamps.** Lamps and an event's objects are now
  faded with the city in the tunnel view. The landmark views are compared with the tiles, and are taken without
  the things that stand on them.
- **Events of lights only.** The viewer's check assumed every event has objects. Fireworks and the torchlight
  procession are tested by their lights at their hour (check C12c).
- **The season check knew nothing of bare trees.** "A season changes only the trees and the green ground" was
  tested as one frame against another. A bare tree casts no crown shadow, so winter changed 16,419 pixels outside
  the masks, 12,295 of them shadows. The rule is now tested in three parts: the map without its trees in every
  season (0 pixels outside the green ground); summer against autumn with the trees in leaf (0); and winter, where
  beside the bare trees the frame is the frame without trees (check V5b).
- **Lamps counted as an event's objects, and the events switch hid the construction sites.** The list of what
  stands on the map is now made in one place: the day's events' objects unless events are off, the sites' unless
  works are off. The check counts an event's objects with the lamps and the sites off.

The funicular's cabin is sized to its way's section, 2.5 m by 3.0 m, which is the default for a way the map gives
no width or height: an assumption.

### 49.11 The gate

The fine build and the whole gate, on the laptop: 71 of 71 stages, 260 checks passed, none failed (184 minutes).
The draft build passed the same gate first. Tests: 273 in Python, 62 in the viewer.

| Check | Result | Limit |
|---|---|---|
| L12.5 seconds two drawn vehicles overlap, per vehicle-hour (a simulated weekday) | 0.126 | at most 0.25 |
| L12.8 stuck vehicles taken off the streets, per hour | 6.0 | at most 10 |
| L4.2 car samples on drawn road | 0.9993 | at least 0.995 |
| L12.4 tram and train samples on drawn track | 1.0 | at least 0.995 |
| L12.6 timetable buses with no room to be put on the streets (of 5,272) | 0.0002 | at most 0.01 |
| L12.7a buses that left a stop early (of 6,119 departures) | 0 | 0 |
| L12.7b seconds late leaving a stop, nine buses in ten | 23.6 | at most 60 |
| L12.1a, X3a to X3d vehicles in tunnels: drawn past a portal, lost, or outside their tube | 0 | 0 |
| LP1 to LP3 lamps outside the area, in a building, in water | 0 | 0 |
| LP5 lit streets' length with a lamp within 1.5 spacings | 0.9993 | at least 0.9 |
| TB1 crown pixels of broadleaved trees in the leafless tiles | 0 | 0 |
| V5, V5b pixels a season changes outside the trees and the green ground | 0 | 0 |
| C13 an event's objects left with events off | 0 | 0 |
| C15 pixels an event's objects shade (10:00) | 8,220 | at least 200 |
| C16 pixels the street lamps light (23:00); vehicles with lamps at night | 120,174; 46 of 46 | at least 200; 41 |
| C17 pixels of water that move in 1.5 s at a weir; with the flow off | 13,889; 0 | at least 200; 0 |
| L13.5, L13.5a site objects that cannot stand where they are; sites with no fence | 0 | 0 |
| C2b panning, frames per second | 119.4 | at least 60 |
| C8 a frame at rest or of a drag (ms) | 8.6 | at most 16.7 |

The release is 2.9 GB on disk at the fine detail (2.2 GB in section 48): the leafless trees add 157 MB as their
own layer and 552 MB as a second merged set.

### 49.12 Known limits

- A bus turning in a junction 4 m wide sweeps the corner.
- A siren that has pulled out to overtake can still meet a vehicle standing beyond the stretch it looked along.
- A lane beside a rail on a street too narrow for both stays on the street: a vehicle there can be nearer a tram
  than its width.
- The funicular's hours and peak hours are assumed. Its lowest 32 m, which the map tags as a tunnel, are solved
  much too steep (the track dives to the valley floor under the station): seen only in the tunnel view.
- In the leafless months no crown casts a shadow, and boughs do not cast theirs. A lamp's light casts no shadow.
  A vehicle's shadow is that of a level box.
- The `buffers` layer has summer crowns in winter.
- Place d'Armes and Place de la Constitution lie outside the test area: recorded, not laid out.
- Construction: only the sites the map knows. Road works are not in the data. A fence seen end-on on a slope
  reads as a dark ladder.
- The release grows by the leafless tree tiles.

### 49.13 Looked over before showing

Pictures of the fine build, whole and cropped:

- **Night** in the Grund: windows, a lamp in the park, the lamps' pools of light on the Knuedler.
- **Winter**, 15 January at 13:00: bare trees at one and four times; trunks brown with their outline, birches
  pale, each foot in a patch of earth.
- **Place Guillaume II** on 5 December at 13:00 and at dusk: the ride, the slide, the advent house, lights in the
  trees.
- **The notes**: the footway at the Bock lies on the ground (10); the Montée de Clausen crosses its gap on a wall
  (11); the gate tower of the Rue du Rham has its two arches and the street runs through (13).
- **The two larger construction sites**: fence, cabin, excavator, earth, pallets. Where a fence runs straight up
  a slope towards the eye it reads as a dark ladder (49.12).
- **The funicular** on its slope: the cabin lies along the track.

Seen and left, because it is not of this step and is a matter of the light's look: **winter midday**. From late
November to late January the sun stays under 19 degrees, the height at which flat ground passes from the
cartoon light's "half lit" to "lit" (`light.json`, bands 0.15 and 0.5 with wrap 0.35). All day the ground sits
on that line: paving comes out blotched, and shadows near black. It was so before this work; it shows more now
that winter is a season one looks at.

### 49.14 Open questions

44, 46, 65, 66, 67 and 69 stand. New:

70. Widen the test area to take in Place d'Armes and Place de la Constitution (a new download of height data)?
71. Construction beyond the sites the map knows: the city's list of road works (a new download)?
72. Winter midday light (49.13): give the ground a light that does not sit on a band's edge under a low sun?

## 50. A low sun's light, the two squares, the city's road works (2 December, $0)

Shown section 49's result, the owner answered on 2 December 2026: it "looks good"; "merge it" (pull request #41);
"fix it" (the winter midday light, question 72); "do it" (the wider test area, question 70); "do it" (the city's
road works, question 71); "yes" (delete the superseded test builds). All on the laptop, at $0. Two downloads, both
approved: the height data for the wider area (98 MB) and the city's list of works (0.1 MB).

### 50.1 A low sun's light (question 72)

Seen in section 49 on a winter's midday: paving blotched like camouflage, shadows near black. It was not winter's:
the same frame came on 24 June at 19:30. Two causes, each of the sun's height, and one rule for each
(`layer-09-light.md` rules 1 and 5; `light.json` sun.toon, grade).

- **The blotches.** The light is a cartoon's, in steps: a face is lit, half lit or not. A face has one tilt, so a
  step is the face's edge. The ground has a tilt of its own at every pixel, and a step there is a contour round
  every hollow. Level ground passes from half lit to lit when the sun is 19° up: for half an hour on a summer
  evening, and all day from late November to late January. On ground that lies (layers 1 to 4), each step is now
  spread 0.2 either side of it; a cliff is a face and keeps its steps (the first trial spread them there too and
  the cliffs went flat).
- **The black shadows.** The owner's finding of 26 November was that a low sun's long shadows must not be as dark
  as noon's; the golden hour was made to begin at 14° for it. Above 14° nothing had changed, and on 21 December
  the sun never climbs past 17°. What the golden hour does for long shadows (more light from the sky, light back
  from the sky opposite the sun, a shadow fading with the distance to what casts it) now begins at 30° and has
  grown to half its full measure at 14°; the golden hour takes it on from where its own is more. Its colours stay
  its own: a winter's noon is not orange.

What did not change: with the sun above 30° not a pixel (the reference view at 13:30 on 24 June); the golden
hour under 10°, which holds the hour the owner approved on 26 November (20:30 on 24 June). Between 10° and 14°
the golden hour's shadows are a little lighter than they were.

Measured on Place Guillaume II at 12:30 on 21 December, the light on the ground as the frame over the ground's own
colour:

| | Before | After | Gate |
|---|---|---|---|
| Sunlit ground: the light's 95th percentile over its 5th | 1.335 | 1.074 | at most 1.12 (V5c) |
| Ground in shadow over ground in the sun, by their medians | 0.229 | 0.317 | at least 0.28 (V5d) |

![Place Guillaume II at 12:30 on 21 December, before and after](img/test_a_g1_low_sun_winter.jpg)

![The Grund at 19:30 on 24 June, before and after](img/test_a_g1_low_sun_evening.jpg)

### 50.2 The wider area (question 70)

The area's west edge ran across Place d'Armes and left Place de la Constitution out. It now runs through the block
between the Rue Philippe II and Place d'Armes, and south to the Pétrusse: both squares, the bastion wall under the
terrace and the valley's corner at its foot, 0.07 km² more. It stops short of the Pont Adolphe and of the tram on
the Boulevard Royal: half a bridge is no bridge.

**Redrawing an area rebuilt nothing.** A stage's key held its code, its parameters, its inputs' keys and the files
it reads, and not the outline of its area: with a new outline every stage was "up to date". The outline (the
geometry of the area's file, not the words about it) is now part of the key of every stage that is not shared by
all areas (`v2/build/graph.py`, unit test).

**The Christmas market on the two squares** (`events.json`, by the city's pages for the season, read on 1 December).
On Place d'Armes the Lëtzebuerger Chrëschtmaart, "de nombreux chalets" round the bandstand: two rings of chalets
round it and a row before the Cercle. The square is planted and a chalet stands on no trunk: 19 chalets
stand. On Place de la Constitution the Wantermaart: the big wheel of 32 m, the golden fir of 13 m, the giant
pyramid, three rides (the page does not name their kinds: roundabouts) and chalets along the terrace's two walls,
clear of the monument and of the terrace's service road. The arrangement is the map's. The trees round both carry
lights from dusk (2,841 in all, 488 before).

![Place de la Constitution on 5 December, by day and at dusk](img/test_a_g1_constitution_xmas.jpg)

![Place d'Armes on 5 December, at dusk](img/test_a_g1_armes_xmas.jpg)

### 50.3 The city's road works (question 71)

The city publishes its works in progress on its own map (the service "Trafic info": "Chantiers en cours", each
work's outline over its streets with its firm and dates; "Fouilles", each dig's address, purpose and dates). It
states no licence; it is used by the owner's decision, as the city's tree register is. On 2 December the list
held 21 works and 22 digs in the city; 4 works and 3 digs touch the area.

The list does not say where on a street a work is, nor which lanes stay open. Its notices say it in words only
("route barrée: à la rue du Nord, entre la côte d'Eich et l'immeuble 17B"). So one rule, simple on purpose
(`layer-13-events.md`, Road works and digs):

- A stretch of street is **closed** for a work when 80% of it or more lies in the work's outline, it lies on the
  ground, it is no main road, no line of the timetable runs on it and no rail lies along it. No vehicle drives it:
  its access flags are 0, as a footpath's, and the simulation's own rule does the rest.
- **Barriers** stand across each end of a closed stretch that meets a street still open. A stretch with an end
  that can hold none is opened again: a street is closed only where it is seen to be.
- **Machines** stand along the closed stretches: an excavator, a heap of earth and pallets for every 150 m.
- A work whose streets all stay open (a main road's) is listed and not drawn.
- A **dig** is a pen of barriers at its address, with its hole and its earth.
- The list is of its day, as the map's own data is: what was in progress on 2 December stands on every date.

| The city's work | Streets in its outline (m) | Closed (m) | What stands |
|---|---|---|---|
| Grand-Rue; Rue du Nord; Rue du Palais de Justice (15 Mar 2026 to 30 Mar 2027) | 187 | 188 | 7 barriers, an excavator, a heap, pallets |
| Brandgässel; Rue Mohrfels; Rue du Pont (14 Apr 2026 to 17 Apr 2027) | 481 | 465 | 6 barriers, 3 excavators, 3 heaps, 3 pallets |
| Boulevard Royal; Rue Laurent Menager; Rue des Glacis (27 Sep 2026 to 16 Dec 2027) | 1,499 | 217 (the Boulevard Paul Eyschen's side lane) | 5 barriers, an excavator, a heap, pallets |
| Pont Adolphe; Rue Paul Séjourné; Rue d'Anvers (4 May 2025 to 14 Oct 2027) | 261 | 34 (a service road) | 8 barriers, a heap, pallets |

The two streets of the area that the city's notices call barred, Rue du Nord and Rue Mohrfels, are closed by the
rule. That it holds elsewhere (the side lane of the Boulevard Paul Eyschen) is an assumption. Of the 3 digs,
2 stand (two in the Rue Louvigny); the one at 25, Beim Beinchen has no place off the lane.

![Rue Mohrfels: barriers and an excavator](img/test_a_g1_road_works.jpg)

### 50.4 What the gate found

- **A test's switch did not take the sites' objects off.** The first gate on the wider area failed at the Grand
  Ducal Palace's cutaway: 206 pixels of the view were an object's and not the tiles'. A heap of earth of the Rue
  du Nord's works stood in the view, and the check had switched the works off: by its hook, which changed the
  switch and did not make the list of what stands anew, as the panel's switch does. One function now does both
  for both (`main.ts` offChanged).
- **Tunnel mouths in the blank.** Looking over the wider area: two dark arches hung beyond the west edge (and one
  had hung west of Place Guillaume II before). The graph goes on past the area's edge and the ground does not; a
  tunnel's mouth is now drawn only inside the area, by one rule the tunnel view's check shares
  (`geometry.portal_shown`, unit test).

### 50.5 The gate

The fine build of the wider area and the whole gate, on the laptop: 72 of 72 stages, 265 checks passed, none
failed (178 minutes). The draft build passed the same gate first, on its second run (50.4). Tests: 278 in Python,
63 in the viewer.

| Check | Result | Limit |
|---|---|---|
| V5c a low sun: the light on sunlit level ground, 95th percentile over 5th | 1.074 | at most 1.12 |
| V5d a low sun: the ground in shadow over the ground in the sun | 0.317 | at least 0.28 |
| L13.5 objects of a site, a road work or a dig that cannot stand where they are | 0 | 0 |
| L13.6 objects of a road work or a dig on a way that stays open | 0 | 0 |
| L13.6a closed stretches a vehicle may drive | 0 | 0 |
| L13.6b ends of a closed stretch with no barrier | 0 | 0 |
| L13.2 events with an object that cannot stand where it is | 0 | 0 |
| L12.5 seconds two drawn vehicles overlap, per vehicle-hour (a simulated weekday) | 0.122 | at most 0.25 |
| L12.8 stuck vehicles taken off the streets, per hour | 6.67 | at most 10 |
| L4.2 car samples on drawn road | 0.9993 | at least 0.995 |
| L12.6 timetable buses with no room to be put on the streets (of 5,278) | 0.0 | at most 0.01 |
| L12.7a buses that left a stop early (of 5,609 departures) | 0 | 0 |
| L12.7b seconds late leaving a stop, nine buses in ten | 24.7 | at most 60 |
| LP5 lit streets' length with a lamp within 1.5 spacings (22,130 m) | 0.9993 | at least 0.9 |
| V5, V5b pixels a season changes outside the trees and the green ground | 0 | 0 |
| C13 an event's objects left with events off | 0 | 0 |
| C16 pixels the street lamps light (23:00); vehicles with lamps at night | 158,921; 54 of 54 | at least 200; 48 |
| C2b panning, frames per second | 110.1 | at least 60 |
| C8 a frame at rest or of a drag (ms) | 5.8 | at most 16.7 |

The release is 3.0 GB on disk at the fine detail (2.9 GB in section 49). The area holds 3 construction sites, 4 road
works with 904 m of street closed, and 2 digs; 39 objects of the Christmas market on three squares.

### 50.6 Known limits

- A street closed for works is closed whole (an edge of the graph): the list does not say which part.
- Works on a main road are not drawn: of the Boulevard Royal's work 217 m of 1,499 m are closed and drawn, of the
  Pont Adolphe's 34 m of 261 m.
- The works stand on every date, also after their end.
- In a narrow street of the old town the camera sees little of what stands in it: the Rue du Nord's excavator and
  the Rue Louvigny's digs are behind roofs from most of the way round.
- The golden hour between 10° and 14° has lighter shadows than the build the owner approved (50.1).
- Place de la Constitution's ground is drawn as grass under its trees: the ground cover's class there. The Gëlle
  Fra's obelisk is not in the building data and is not drawn.
- The Kinnekswiss (the Wanterpark) lies outside the area.

### 50.7 Looked over before showing

The two squares on 5 December by day and at dusk; the road works of the Rue Mohrfels, the Rue du Nord and the
Boulevard Paul Eyschen; the digs; the new west edge and the Pétrusse corner; winter's midday on Place Guillaume II
and in the Grund; a summer evening at 19:30; summer noon and the golden hour at 20:30 against the build before.
Seen and left: at dusk a lit shop front's glow at the very edge of the area spills a little onto the blank beyond
it (it was so before).

### 50.8 Housekeeping

Pull request #41 merged into `v2` (the owner's word). The superseded test builds deleted (the owner's word): 387
build folders that no stage's current build names, 11.4 GB; the test data went from 18 GB to 6.1 GB. Kept: every
current build, and the bake-off's folders (2.9 GB), which are not builds of this kind.

### 50.9 Open questions

44, 46, 65, 66, 67 and 69 stand; 70, 71 and 72 are closed. New:

73. The closed streets: is one rule from the outlines right (the Boulevard Paul Eyschen's side lane is closed by
    it), or only the streets the city's notices call barred, written out by hand?
74. The works of the list's day stand on every date: keep, or show each only between its dates?
75. The bake-off's folders (2.9 GB, the three art methods of gate G2): delete?

## 51. Winter trees in snow, a livelier Christmas market, streets normal cars keep off (2 and 3 December, $0)

Shown section 50's result, the owner answered on 2 December 2026: "christmas markets are so dull, make them better
also add animations"; pull request #42 merged ("yes"); "some parts of the city, normal cars cannot go"; the
superseded builds and the bake-off's folders deleted ("do it"); and, while that was being done: "also trees without
leaves are so ugly, what can we do?", with a picture of the wood at Fort Thüngen. To questions 73 and 74 the answer
was "do it", read as the recommended of each: the one rule for closed streets stays, the works stand on every date.
All on the laptop, at $0, with no download.

### 51.1 Winter trees

**Why they were ugly.** The picture showed a thicket of black sticks on dark green. The trees' own colours were
their bark's, brown, grey and white: the look's black outline is as wide as a thin limb, and inked every limb
black.

**Eight looks, three sheets.** Asked "what can we do?", the owner was shown, on the same wood and on Place
Guillaume II:

| Sheet | Looks | The owner |
|---|---|---|
| 1 | A brown branches (the outline in bark, not black); B branches in a soft haze; C frosted crowns | "don't like any of them, other options?" |
| 2 | D stout brown trees; E stout trees with clumps of last leaves; F golden crowns | "still bad, do some research" |
| 3 | G stout bare trees in snow; H snow-capped crowns | G |

The research, between sheets 2 and 3: how illustrated winter towns and isometric games draw winter trees. Almost
none shows a bare tree on green ground. They stand against snow, or keep a full crown under snow; a painter of ski
maps lays the shadows on the snow first and draws a thin wood as its trunks. What was missing was the setting, not
the tree.

**What is built** (`layer-07-trees.md`, "A cartoon's tree, in snow"; `layer-11-seasons.md` rule 2; `layer-14-look.md`
rule 2):

- A leafless tree is a cartoon's, few limbs and stout: the trunk 1.5 times its species' width, four or five boughs
  (five to seven before), three branches a bough, no twigs, no limb thinner than 0.24 m.
- In the leafless months a trunk's or a limb's outline is a darker tone of its own bark, not the ink's black.
- Snow lies by the day, from December to the end of February, and in a winter chosen by hand; the snow switch has
  the last word. It lies under the bare trees (a leafless crown is no cover) and on their boughs. From 15 to 30
  November and in March the same trees stand on the ground as it is.

**Found looking over the first build with snow by the day, and fixed by rule:** the river was white and the
boulevards were gone. Snow does not lie on water; on the ways it lies thinly (0.3 of it: they are cleared), and
on what stands for a season, a chalet or a ride, 0.45 of it, so a roof keeps its colour. And the conifers had been
turning gold in autumn with the rest: a conifer keeps its green the year round.

![The wood at Fort Thüngen on 21 December: before, and now](img/test_a_g1_winter_wood.jpg)

![The Grund on 21 December at 14:00](img/test_a_g1_winter_grund.jpg)

### 51.2 The Christmas market

- **The chalet** was all dark boards. It is honey boards on a dark plinth, a roof in the chalet's own colour (red,
  green, blue or gold in turn along a row) with white boards along its eaves, a striped awning over a counter with
  its goods, a fir garland with red bows, coloured bulbs, a lit star.
- **More on the squares:** strings of coloured bulbs between posts, small firs with their lights, an arch at the
  way in to Place d'Armes and to Place de la Constitution, a fir before the Cercle; gold garlands and coloured
  lights on the tall fir. 64 objects on the three squares (39 before).
- **What turns.** A model may now have turning parts, each a pivot, an axis and a speed. The roundabouts and the
  reindeer ride go round their mast; the big wheel's rims and spokes turn on its axle, a turn a minute, and its
  twelve cabins are carried round hanging level; the pyramid's sails turn and its figures go round, the middle
  storey's the other way. Two rides of a kind do not turn as one.
- **What twinkles.** A festive bulb glows from dusk, each between 0.45 and 1 of its light by its own place.
- **Lit bulbs were black dots.** The look's outline covered every small bulb, by day and by night. A lamp's glass
  and a festive bulb are light, not things with an outline: they are not inked.
- With the simulation off everything stands. While an event's objects are on, the map is drawn frame after frame.

Measured on Place de la Constitution on 5 December, two frames 1.5 seconds apart: 21,622 pixels differ by day
(the rides), 26,338 at 18:30 (the bulbs too), none with the simulation off (checks C18, C18a, C18b).

![Place de la Constitution on 5 December: by day and at dusk](img/test_a_g1_market_constitution.jpg)

![Place Guillaume II at dusk](img/test_a_g1_market_knuedler.jpg)

### 51.3 Streets normal cars keep off

The map's data already said which streets are for their residents (4.6 km in the area), and the simulation kept
through traffic off them, at half their kind's cars. Two changes (`layer-12-vehicles.md`, "Where normal cars cannot
go"):

- A living street (walkers first, 20 km/h) is no way through. The Montée du Grund, the Rue Sigefroi and the
  Boulevard de l'Alzette carry no residents' tag in the data and had through traffic: 1.7 km of the area's streets.
- A street for its residents has a quarter of its kind's cars, not a half.

Not in the data, and not done: a street closed by a bollard (the data here holds ways, not the barriers on them),
and hours of the day. Where a car still drives where it cannot, a note on the map at the place names it.

### 51.4 The gate

The fine build and the whole gate, on the laptop: 72 of 72 stages, 268 checks passed, none failed (168 minutes).
The draft build passed the same gate first (282 checks, on its first run). Tests: 279 in Python, 64 in the viewer.

| Check | Result | Limit |
|---|---|---|
| C18 the rides turn: pixels that differ between two frames 1.5 s apart, by day | 21,622 | at least 200 |
| C18a the bulbs twinkle: the same at 18:30 | 26,338 | at least 200 |
| C18b the same two with the simulation off | 0 | 0 |
| TB1 crown pixels of broadleaved trees in the leafless tiles | 0 | 0 |
| TB2 trunk and bough pixels in the leafless tiles over the trunks' in leaf | 9.8 | at least 1.5 |
| V5, V5b pixels a season changes outside the trees and the green ground (without snow) | 0 | 0 |
| V5c, V5d a low sun: the sunlit ground's spread; the shade over the sun | 1.073; 0.317 | at most 1.12; at least 0.28 |
| L13.2 events with an object that cannot stand where it is | 0 | 0 |
| C13 an event's objects left with events off | 0 | 0 |
| L12.5 seconds two drawn vehicles overlap, per vehicle-hour (a simulated weekday) | 0.119 | at most 0.25 |
| L12.8 stuck vehicles taken off the streets, per hour | 2.96 | at most 10 |
| L4.2 car samples on drawn road | 0.9993 | at least 0.995 |
| L12.6 timetable buses with no room to be put on the streets (of 5,278) | 0.0 | at most 0.01 |
| L12.7a buses that left a stop early (of 5,619 departures) | 0 | 0 |
| L12.7b seconds late leaving a stop, nine buses in ten | 19.9 | at most 60 |
| C16 pixels the street lamps light (23:00); vehicles with lamps at night | 159,127; 54 of 54 | at least 200; 48 |
| C2b panning, frames per second | 111.0 | at least 60 |
| C8 a frame at rest or of a drag (ms) | 7.8 | at most 16.7 |

With the living streets closed to through traffic and the residents' streets quieter, a simulated weekday has 2,747
vehicle-hours in the area (3,218 in section 50) and 71 stuck vehicles taken off (160). The release is 2.9 GB at the
fine detail (3.0 GB in section 50: the stout trees' tiles are smaller).

### 51.5 Known limits

- Snow is the map's winter, not Luxembourg's weather: it lies every day from December to February.
- In the leafless months no crown casts a shadow, a conifer's neither, and snow lies under the conifers too.
- A ride's shadow is its box's at rest: the wheel's shadow does not turn.
- What stands in a market is the map's arrangement; the page of the city names the things, not their places.
- Bollards and hours are not in the data (51.3).
- The map is drawn frame after frame while an event's objects are on, also with the vehicles off.

### 51.6 Looked over before showing

The three squares on 5 December by day and at dusk; the big wheel at two moments; the wood at Fort Thüngen and
the Grund on 21 December; the same wood on 20 November (bare, no snow); Place Guillaume II at dusk in snow.

### 51.7 Housekeeping

Pull request #42 merged into `v2` (the owner's word). Deleted (the owner's word): the builds that section 50's
work superseded, 137 folders and 5.7 GB, and of the bake-off's folders everything that can be made again, 2.3 GB.
Kept: the paintings paid for on the GPU (0.6 GB), which cannot be made again for nothing. The test data went from
12 GB to 4.0 GB.

### 51.8 Open questions

44, 46, 65, 66, 67 and 69 stand; 73 and 74 are closed (the one rule; every date); 75 is done but for the paid
paintings. New:

76. The paid paintings of the bake-off (0.6 GB): delete too?
77. Snow from December to February by default: right, or only with the switch?

## 52. The golden lady, the city's statues, the Gëlle Fra's stalls, the advent-calendar house (3 December, $0)

Shown section 51's result, the owner on 3 December 2026: "the christmas markets at gella ferra has stalls, also the
advent calendar thing in place guilmmui is in the wrong place and it's bigger"; "also the golden lady is missing";
"and the status in luxembourg city are missing". Asked two things, the owner: the house stands "kind of in the
middle and it's left is facing the church"; and "yes, fetch it" to OpenStreetMap's statues (one download, 0.04 MB).
On the laptop, at $0.

### 52.1 Monuments

The map's data held ways, buildings and shops; of what stands in a square it had nothing (section 50 listed the
Gëlle Fra's obelisk as a known limit). OSM maps the statues, memorials and obelisks: 183 in the city, 59 in the
test area, each a place, a kind and often a name. Nothing says what one looks like, so each is drawn by its kind
(`layer-13-events.md`, Monuments): a statue is a plinth and a bronze figure, a work of art a form on a low base, an
obelisk an obelisk, any other memorial a slab of stone. Two have a model of their own:

- **The Gëlle Fra**: a granite obelisk of 21 m on a stepped base, the gilded lady on its top holding her wreath
  out, two bronze figures at its foot. She is lit by night. Its shadow is a cone's, not a box's.
- **William II on his horse** on Place Guillaume II, side on to the map's eye.

40 stand in the area (the two, 7 statues, 20 sculptures, 9 memorials, 2 obelisks). Left out: 8 that hang on a wall
or lie in the ground (plaques, murals), 7 inside buildings (a museum's pieces), 4 second entries of one monument.
They are always on the map, with a switch of their own, and nothing of an event stands on one.

![The Gëlle Fra, and William II on Place Guillaume II](img/test_a_g1_monuments.jpg)

### 52.2 The two squares

- **The Gëlle Fra's market.** The city's page for the Wantermaart: 40 chalets round the Gëlle Fra, two children's
  rides and trampolines. There were 10 chalets along the walls. Now rows along both walls and back to back behind
  them, a row along the north side and two rings round the monument: the terrace's trees leave room for 30.
- **The advent-calendar house** is 12 m high by the city's word. It was 9 m, and stood at the square's east end.
  It is a house of three storeys, 8 m by 12 m, under a wide roof with lights along its eaves, and stands west of
  the horseman with its front to the east along the square: the cathedral's side is on the left of one who looks
  at it. The reindeer ride is west of it, the slide along the north-east side, chalets along the north side.
- 94 objects on the three squares (64 in section 51).

![Place de la Constitution on 5 December: by day and at dusk](img/test_a_g1_market_constitution.jpg)

![Place Guillaume II at dusk](img/test_a_g1_market_knuedler.jpg)

### 52.3 What the gate found

A statue before the cathedral stood in 2 pixels of its cutaway's opening, in the frames that measure the opening's
light. A landmark's views are compared with the tiles and with the opening's own light: they are now all taken
without what stands on the map as models, by one list in the check's script.

### 52.4 The gate

The fine build and the whole gate, on the laptop: 73 of 73 stages, none failed (104 minutes; the tiles are those of
section 51, only the models, the events and the checks ran). Over all check stages 371 checks pass. Tests: 282 in
Python, 64 in the viewer.

| Check | Result | Limit |
|---|---|---|
| L13.7 monuments outside the area, in a building, in water or off their ground | 0 | 0 |
| L13.7a monuments with a model of their own that the map does not have | 0 | 0 |
| L13.7b objects of an event that stand on a monument | 0 | 0 |
| L13.2 events with an object that cannot stand where it is | 0 | 0 |
| C13 an event's objects left with events off | 0 | 0 |
| C18, C18a the rides turn; the bulbs twinkle (pixels that differ in 1.5 s) | 19,845; 25,388 | at least 200 |
| C18b the same with the simulation off | 0 | 0 |
| K3v the cutaways' openings lit by the sky only (pixels that are not) | 0 | 0 |
| L12.5 seconds two drawn vehicles overlap, per vehicle-hour | 0.119 | at most 0.25 |

### 52.5 Known limits

- A monument's look is its kind's, but for the two named: Grand Duchess Charlotte, the Dicks-Lentz monument, the
  Hämmelsmarsch and the Renert are a statue, an obelisk and sculptures of the common kind.
- Which way a monument faces is not in the data: towards the map's eye, but for the horseman.
- The house's place is from the owner's words, not from a plan: which way its front faces is my reading of them.
- 30 chalets stand at the Gëlle Fra, not 40: the survey's trees on the terrace leave no room for more.

### 52.6 Open questions

44, 46, 65, 66, 67, 69, 76 and 77 stand. New:

78. The advent-calendar house: is its front to the east right, or the other way?
79. Which other monuments should have a model of their own?

## 53. The statues as they stand (3 December, $0)

Shown section 52's monuments, the owner on 3 December 2026: "make the status more real to reality". They were a
plinth and three blocks for a figure, in the lamp posts' dark and the fair's cream. On the laptop, at $0, no
download.

### 53.1 What was done

Photographs of each named monument were looked at first (the Gëlle Fra, William II, Grand Duchess Charlotte, Dicks
and Lentz, the Hämmelsmarsch, the Renert, Melusina, the town hall's lions), and each was then drawn as it stands
(`layer-13-events.md`, Monuments; `models.py`; `monuments.json`):

| Monument | Before | Now, from its photographs |
|---|---|---|
| Gëlle Fra | an obelisk, a block figure holding a box out | the lady in her long dress, both arms raised, a laurel wreath over her head; two bronze soldiers at the foot; lit by night |
| William II | dark blocks on a cream plinth | green bronze: the horse striding, a fore leg lifted, his hat held out; a grey granite plinth with a bronze coat of arms |
| Grand Duchess Charlotte | the common statue, scaled | a slender figure of 2.75 m in dark bronze, dress and cape, her hand held out, on two wide round steps |
| Dicks and Lentz | the common obelisk | a basin, a pedestal with figures, a slim column, a dark lion sitting on it |
| Hämmelsmarsch | the common sculpture | the players in their hats and their sheep, green bronze, over a six-sided basin of red stone |
| Renert | the common statue | a tapering pillar of pale stone, a basin, the medallion, the fox on top |
| Melusina | left out (her edge was over the water) | the magenta mermaid on her white block, her tail to the ground |
| The town hall's lions | two common statues | two maned lions in green bronze on their plinths |

- A body is round limbs between points now, not blocks; the common statue's figure too.
- The palette has the monuments' materials: green bronze, dark bronze, granite, pale stone, gilding, a basin's
  water, the Melusina's magenta. (A colour comes from the palette, check P-1, so every tile was built again.)
- A monument on a bank stands where only its edge is over the water.

![The Gëlle Fra by day and by night, William II, Grand Duchess Charlotte; the Renert, Dicks and Lentz, Place Guillaume II, Place de la Constitution in December](img/test_a_g1_monuments.jpg)

### 53.2 The gate

The fine build and the whole gate, on the laptop: 73 of 73 stages, none failed (166 minutes). Tests: 282 in
Python, 64 in the viewer. L13.7, L13.7a, L13.7b (the monuments stand where they may, the named are there, no
event's object stands on one): 0. P-1 (colour literals in the layer code): 0. 51 models, 64,554 vertices (39 and
39,708 in section 51).

### 53.3 Known limits

- Three of the named stand where the map's eye does not reach them: the Hämmelsmarsch in its lane, the lions and
  Melusina behind a building. They were looked at on a copy in the open.
- 31 monuments are still of the common kinds (a statue, a sculpture, a memorial stone, an obelisk).
- Which way a monument faces is not in the data: towards the map's eye, or side on where that shows it best.

### 53.4 Open questions

44, 46, 65, 66, 67, 69, 76, 77 and 78 stand; 79 is answered in part. New:

80. Which of the other 31 monuments should be drawn as they stand (the Monument de la Solidarité, the Kaddish,
    the Saltimbanques, the Fontaine aux colombes)?

## 54. The statues face as they stand; four more; the advent house; what moves casts less (3 December, $0)

Shown section 53, the owner answered on 3 December 2026: "orientation of the status are not correct"; "after fix yes"
(merge pull request #43); "yes" (draw the other monuments as they stand); "fix it for me" (the advent house's
front); "yes" (delete the superseded builds and the paid paintings); "the shadows of cars and other moving things are
too mauch". (Their other points, live weather, rotation, the cutaways and the loading, are the next pull request's.)
On the laptop, at $0, no paid run. One look at the state's aerial photograph of 2023 (geoportail.lu, in the
browser, as for section 50) and at photographs found by image search.

### 54.1 Which way each faces

Nothing in the data says it, and no page found does. Each named monument's facing is read from the aerial photograph
(its own axis, its forecourt, its shadow) and from photographs with a known building behind it
(`monuments.json`; `layer-13-events.md`, "Which way a monument faces"):

| Monument | Faces | From |
|---|---|---|
| Gëlle Fra | north by east, to the Boulevard Roosevelt (the soldiers and the lady above them) | the plinth's shadow; the savings bank's tower behind it |
| William II | east, to the Rue de la Reine and the palace | the town hall behind his left side |
| Grand Duchess Charlotte | north by east | the cathedral's spires behind her |
| Dicks and Lentz | its back to the houses of the square's west side | the square's photographs |
| The Renert, the town hall's lions | north, onto the square | the cathedral behind the Renert |
| Melusina | over the Alzette, her back to the path | photographs from the path |

So the map's eye, in the south-east, sees the back of some, as one standing there does. Any other monument has its
back to the nearest wall within 12 m, and in the open faces the map's eye. Check L13.7d (gate): 0 that face
otherwise.

### 54.2 Four more as they stand

The Monument national de la Solidarité (its three curved concrete walls where the photograph has them, the masts,
the flame in its turquoise dish), the Kaddish (pink granite rising like a flame), the Saltimbanques (five bronze
players about a white block) and the Fontaine aux colombes (a basin, a bowl running over, a flight of doves).
Their materials are in the palette. 27 monuments are still of the common kinds.

### 54.3 The advent house

Its calendar is under a chalet's gable now, as in the newspaper's photographs, and its front is to the west with its
own left side to the cathedral; the map's eye sees its back and its eaves' lights.

### 54.4 What moves casts less

Every car dragged its box's shadow, as dark as a house's and up to 40 m long. A vehicle's shadow is 0.45 of a full
one, at most two of its heights long, fading over its last half (`light.json` moving). A thing of rods and air (the
big wheel, a crane's mast, the trampolines) casts 0.3 of a shadow (its box's was a slab 32 m wide over the market);
a model of several things apart casts each thing's (a string of bulbs its posts', the Solidarité its walls')
(`layer-09-light.md`, C15).

![The Gëlle Fra facing the boulevard; William II riding east; Charlotte; the Solidarité; the Kaddish behind its roofs; the Saltimbanques; the advent house from behind at dusk; the cars' shadows at 18:30](img/test_a_g1_monuments_facing.jpg)

### 54.5 Faster rebuilds

A stage that draws tiles now takes the palette without the paints only the models use, and the light without the
groups only the viewer reads (`build/stages.py` MODEL_PAINTS, VIEWER_LIGHT; unit tests). A statue's colour or a
shadow's strength is a new release, not 165 minutes of tiles.

### 54.6 The gate

The fine build and the whole gate, on the laptop: 73 of 73 stages, none failed, 274 checks passed. Tests: 286 in
Python, 64 in the viewer. 55 models, 73,362 vertices.

### 54.7 Housekeeping

Deleted (the owner's word): the builds that section 53's work superseded, 137 folders, and the bake-off's folders
with the paid paintings (0.6 GB). The test data went from about 12 GB to 3.3 GB.

### 54.8 Open questions

44, 46, 65, 66, 67 and 69 stand; 76 to 80 are closed (the paintings deleted; live weather; facing fixed; four more
monuments). The rest of the owner's points of 3 December are the next section's.

## 55. Live weather with a switch; a first visit that does not wait; furnished cutaways (3 and 4 December, $0)

The owner on 3 December 2026: "no I want live weather with the ability to switch"; "the cutaways are not that
good" (asked, they picked furnished rooms, samples first); "the performance is not that good and you have to wait
for a lot of things to load" (asked when: "When I open the page, When I zoom or pan, It stutters"). Rotation, their
other point, is its own pull request. On the laptop, at $0, no paid run.

### 55.1 The weather

The city's weather now, from Open-Meteo (free for non-commercial use, data CC BY 4.0, credited in the panel), asked
on load and every 15 minutes; on today's map only, never in a test's browser or with `?nosim`. Or picked, with
`?weather=` or the panel's switch: clear, cloudy, fog, drizzle, rain, snow, storm (`weather.ts`; `layer-11-seasons.md`
rule 4). Clouds take the sun's direct light and most of its shadows; rain wets the open ground and falls in streaks
slanting with the wind; snow falls and lies; fog fills the Alzette's and the Pétrusse's valleys first and covers the
outlines too; a storm flashes. Snow no longer lies by the calendar, December to February: it lies as the weather has it.

![Clear, cloudy, fog in the valleys, drizzle; rain, snow, storm, snow at dusk over the Christmas market](img/test_a_weather.jpg)

### 55.2 Nothing that arrives stops a frame

Measured first: panning over tiles already loaded dropped no frame, and the map's own draw takes under 2 ms; tiles
arriving made up to 26 frames late in 10 s, the worst by 84 ms. So (`compositor.md` rule 10):

- a data tile, and the 16 MB shadow height map, is unpacked in a pool of workers, off the frame;
- a loaded tile goes to the GPU in the frame's own time, at most 4 ms of uploads a frame, the coarse first; its
  textures come from a pool and go back to it when it is evicted;
- the traffic's ten-minute warm-up runs in slices of 8 ms a frame (it was 6,000 steps at once);
- the release keeps its big files deflated beside themselves (`<name>.z`): the first visit downloads 26 MB, not 35 MB.

One upload still stalled for up to 60 ms in the measurements, taken while a build held the laptop: it is to be
measured again on a quiet machine.

### 55.3 Furnished cutaways

The cut opened onto empty beige floors. `interiors.py` furnishes it by one rule from what the building is: a grid of
rooms with low walls and doorways, wallpaper over a dado, windows on the outside walls, a floor (parquet, marble,
carpet, stone, boards) and furniture: the palace's state rooms a carpet, a table and gilt chairs or settees, a
chandelier and a portrait; plain rooms a desk and bookcases; the abbey's exhibition rooms panels, a case and
benches; a church its pews. Nothing rises through a roof: each piece is cut down to the ceiling at its corners and
middle (the gate found partitions and a bookcase standing through the sloping roofs, and so this).

![The Grand Ducal Palace and the Neumünster Abbey cut open, furnished](img/test_a_cutaways_furnished.jpg)

The checks read a furnished room (`landmark-cutaways.md`): K5f (gate), every piece of furniture and every low wall
stands in the rooms, in neither a wall nor the open air: 0 that do not, of 17,877 pixels in the palace and 11,556 in
the abbey; K3 on a furnished room, every pixel away from the edges and the ink is one of the palette's cutaway paints,
so no light is baked: 0 that are not. (The rooms' different paints make the old measure of faces turned different
ways meaningless there; it is kept as information.)

### 55.4 The gate

The fine build and the whole gate, on the laptop: 73 of 73 stages, none failed. Tests: 286 in Python, 67 in the
viewer.

### 55.5 Open points

- The stall of one upload (55.2), to be measured on a quiet laptop.
- In the abbey's north room, rows of thin brown marks across the far wall: seen at three times, not yet explained.

## 56. The map turns

The owner, 3 Dec 2026: "I want the ability to be able to rotate the map like rio map". Asked, they chose four
directions, a quarter turn at a time, with buttons and keys and a smooth turn, one more direction built first to
check it.

### 56.1 Four cameras

The camera stands in the south-east as before (heading 0) or a quarter turn further counter-clockwise each: the
north-east (1), the north-west (2), the south-west (3) (`camera.md`, "Heading"). A heading turns the plan by −90°
times it before heading 0's formulas, so the sums stay exact and heading 0 is the map it was, to the last bit. Each
heading is a release of its own, built with `V2_HEADING=<h>` (about 58 minutes of stage time on the laptop, 29 MB of
release) and served beside the first as `h<h>/`. What is drawn for a view is built again for each (the tiles, the
windows, the labels, the tubes); what the world holds is shared (the shadows' height map, the vehicles, the models,
the lamps, the events).

![The four directions: from the south-east, the north-east, the north-west and the south-west](img/test_a_rotation.jpg)

### 56.2 The turn

Q and E, or the two buttons on either side of the compass, turn the map a quarter. The point at the middle of the
screen stays there: its place in the world is found from the depth under it, and the new heading's view is set on
it. The frame before the turn spins out over the new one, the ground turning about the middle (650 ms, none with
reduced motion), and the compass's needle turns with it. A turn and a turn back come within 3 m of where they
started. The address keeps the heading (`?heading=`); its x and y are that heading's map pixels. Measured on the
laptop, a turn from the south-west to the south-east, whole commune on the screen, took 0.85 s, no frame over 26 ms.

### 56.3 What a turned camera needed

- A painted interior (the cathedral's) is of one camera's view: it is used for its own heading alone, and the
  other headings draw the furnished rooms (section 55.3).
- A turned camera's depths can all be below 0. The shaders had taken a depth below 0 for an empty pixel, and drew
  nothing; an empty pixel's depth is now a sentinel (`NO_DEPTH`).

### 56.4 The gate

Heading 0's gate, after the change of the shaders: 73 of 73 stages, none failed. Tests: 296 in Python, 71 in the
viewer. The other headings: their builds, 42 of 42 stages each, and looked at in the viewer by day and by night.

The gate found the turn's look for the other headings (a HEAD for each `h<h>/index.json`) among C5's failed
requests: the browser reports a HEAD aborted though its answer came (the viewer found all four headings). The dev
server now answers a HEAD with the headers alone, the viewer looks once the first view is drawn, and C5 lists a
HEAD (C5d) without counting it.

### 56.5 Open points

- Publishing the other headings (`h1/` to `h3/` beside the release): until then the published map has no turn
  buttons (they show only where two headings are found).
- The checks of the viewer (`viewer_checks.mjs`, `xray_checks.mjs`) and the previews look from heading 0 only.

## 57. Birds, parked cars, sound, the landmarks' boxes, the real liveries, the wind; shadows, the night and the labels

The owner, 4 Dec 2026, after the turning map was merged, in twelve points: birds "going around (don't over do it)";
"cars parked in the street"; "some dynamic ambient sound"; on the famous buildings and monuments "a box to be open on
top right with information, website, picture and other good stuff (don't over do it) also on click the cutway should
be visible"; buses, trams and trains "more like the real ones ... specially color wise"; "a subtle wind movement
animation for trees"; "some shadows are weird, specially trees", and the railway viaduct's; "there is a big
luxembourg flag somewhere, add it"; the labels make the map "so crowded"; a review note; "the yellow color of the night
in v1 is much better and cozy". Asked, they chose: the sound made in the browser; the boxes' pictures and text
downloaded and kept; the labels by importance and zoom; the fixes first.

### 57.1 The shadows of a low sun

The weird shadows were the winter afternoon's: at 3 to 10 degrees a tree 15 m tall casts a shadow 80 to 280 m
long, which the march reads at points far apart, so a lawn showed rows of dotted crowns, and a viaduct's deck
shaded itself in streaks. A cast shadow now falls as from a sun at least 16 degrees high (light.json
march.min_cast_el_deg; the light and the colour of the hour are the real sun's), in the viewer and in the checks'
reference alike: a shadow is at most 3.5 times as long as what casts it.

![The Clausen viaduct at 15:30 on 4 December: before, and now](img/test_a_shadows_low_sun.jpg)

### 57.2 The night, warm as v1's

Four versions against v1's night picture; the closest kept: sodium amber lamps that reach farther and light the
streets in pools, orange windows and more of them lit, a deeper and darker blue, less moon.

![The night before, and now](img/test_a_night_cozy.jpg)

### 57.3 The labels

A label has a tier: the city's best-known places and its quarters from afar; the other landmarks; the streets; the
small places only from near (labels.ts). A name that reads as a code ("LB004"), a word of one or two letters, or a
place named twice near by is not shown, and every label keeps 8 px clear round it. The whole commune shows twelve.

![The whole test area at night: twelve labels](img/test_a_labels_far.jpg)

### 57.4 The landmarks' boxes

A tap on a landmark (its pin, its building, or near its place) opens its box at the top right: up to three
photographs with their credits, its name and local name, its quarter, v1's text, four facts at most, how to visit,
and links to its website and its Wikipedia page; the cathedral, the palace and the abbey open cut away with it
(and close as they were). The text and the photographs are v1's landmark cards, in the repository; the websites
are Wikidata's (P856, 43 of the 120 items found: v2/data/fetch/landmark_sites.py). The release keeps them as
info.json and info/ (24 MB, read only when a box opens).

![The Grand Ducal Palace's box, the palace cut open](img/test_a_infobox.jpg)

### 57.5 The vehicles as they are

From photographs on Wikimedia Commons: the city's buses in AVL's Multiplicity livery (white, blocks of orange,
yellow, green, red, blue and pink, an orange front); Luxtram's trams silver with a charcoal glass band and front; CFL's
double-deck trains white with a red nose and a green panel at the bicycles' door; the funicular silver over red.

![A Luxtram and the city's buses](img/test_a_liveries.jpg)

### 57.6 What moves

- The trees in the wind: in the light pass a crown's pixel takes a little of its neighbour's colour across the wind
  and lightens and darkens a little, in gusts that run over the crowns; at least a breeze, more with the weather's
  wind. The crowns' outlines stay.
- Birds: four small flocks over places far apart, circling 35 to 80 m up, flapping and gliding; by day, drawn as
  an illustrated map's pale "v" in the map's ink, and only from near enough to see them (birds.ts).
- Parked cars: along the kerbs of the residential, unclassified and tertiary streets, a place every 6 m and 55 % of
  them taken, none near a junction, on a bridge, in a tunnel, on a living street (the Corniche) or where the height
  map has a building or a wall: 673 in the test area.
- The big flag on the Place de la Constitution: a 30 m pole (OSM has it, untagged; its shadow in the 2023 aerial
  photograph), the flag red, white and light blue, a wave running out along it (models.py big_flag, a part that
  waves: wave_along). The pole stands 16 m outside the test area: it shows in the commune's build.

![Birds over the trees](img/test_a_birds.jpg)

### 57.7 The sound

Made by the browser, nothing downloaded (sound.ts): the wind, the city's hum by the hour's traffic, the rivers where
water is on screen, rain, birds by day and crickets on a summer's night, more where there are trees, and the hour
struck by a bell from 7 to 22. Each follows what the screen shows (a grid of points read for their kind, once a
second) and how near. Off until turned on; a volume in the panel.

### 57.8 The review note

"tunnel portal here? in a building?": the arch is right, the Rue Wiltheim runs through the Three Towers Gate
(OSM tunnel=building_passage). The gate was drawn as a rendered house; it is sandstone now (landmark_styles.json).

### 57.9 The gate

The gate passes, 73 of 73 stages (`v2/docs/results/g3_test.json`); Python tests 297, viewer tests 75. Its first run
failed two viewer checks that this round's new motion caught, not the map: C17b (two frames with the water stilled
must be the same) now sees the birds and the crowns' sway, so the check turns those off too; C16c (vehicles with
lamps at night) counted the parked cars, whose lamps are off by design, so the check leaves them out.

### 57.10 Open points

- The Three Towers Gate is still a house in shape (21.6 m, a mansard roof, rows of shuttered windows); its towers and
  their few openings would need its own model, from photographs.
- The parapet along the Clausen viaduct's deck still casts a narrow band with a saw-tooth edge under a low sun.
- The flag shows only in a build that has the Place de la Constitution's bastion.

## 58. The windows' glass, the Three Towers Gate and the viaduct's railing

The owner, 5 Dec 2026: "another thing in v1 that made the design beutiful was the size of window and relection of the
sky in them. I want you to do couple of samples so I can compare". Then, asked what is left before the whole city:
the Three Towers Gate and the viaduct's railing, "both before".

### 58.1 The windows

Four samples of the same streets (`img/test_windows_samples.jpg`): A, the map as it was (dark glass); B, the same
windows with the glass a pale sky, deeper at the sill, and a sheen across it; C, tall windows as the old town's
(1.2 x 1.9 m, 2.4 m apart) with that glass; D, larger again. The owner first took C with a deeper blue, then, with
the samples open side by side: "go with B". B is built (`img/test_windows_sky_glass.jpg`): the sizes of
`params.json` (facades) are unchanged, the glass is `facades.glass` and three colours of the palette
(`window_sky_top`, `window_sky_low`, `window_sheen`).

A shutter is now half its window's width and shares the wall with the next opening on its floor
(`art_a.shutters_of`): narrowed to leave 0.15 m, left out under 0.3 m. It was written for C's closer windows and
holds for any size.

A lesson on samples. The viewer draws the merged far set at every zoom, and the leafless one from mid November to
the end of March. The first samples changed the buildings' tiles only and looked like the old map; the second had
the far set but opened on today's date, so on the leafless set, unchanged: "when I open them they are all the same,
please check it before sending it to me". A sample is a release of its own, with both far sets, and every link is
opened as the owner will open it before it is sent.

### 58.2 The Three Towers Gate

Section 57.10 said the gate "is still a house in shape". That was wrong: the city's 3D model has the square gate
tower, the round towers and their pointed roofs. What made it a house was the house rule, which gave it rows of
shuttered windows and a door, and its west round tower, a building of its own in the survey, was pink plaster.
A landmark may now be of the kind `fortification` (`landmark_styles.json`, facades rule 36, `facades.fortify`):
its surveyed shape in sandstone under slate, with none of the house rule's openings. Its real openings, a few small
ones, are not in any data and are not drawn. Both buildings of the gate are of that kind
(`img/test_three_towers_gate.jpg`). F8 (a building on a street has a door) does not ask a fortification for one
and lists them (F8b: 2).

### 58.3 The viaduct's railing

Under a low sun the Clausen viaduct's deck showed a band of shadow with a saw-tooth edge. The railing is 0.5 m
thick, one cell of the shadow height map, so it was in every other cell along a slanted line. Parapets and railings
are now left out of the height map (`light.cast_tris`); decks, arches and piers cast as before. The deck is clean at
7:00 and at 19:48 (`img/test_viaduct_deck_0700.jpg`).

### 58.4 The vehicle detector and a roof turret

With the pale glass the detector (brief 9, no vehicle in the art) found "a bus": a round stair turret on a roof with
two windows on its flat face, score 0.117 against the limit 0.1 (`img/test_detector_roof_turret.jpg`). Nothing is
wrong in the drawing. The model scores every box against every query, so it is now also asked for "a dormer" and
"a turret on a roof", and a box counts as a vehicle when a vehicle is what it scores highest as (`owl_detect.py`,
`detector_queries_not`). The turret scores 0.122 as a dormer; it is listed, not hidden (D8). Control: on two aerial
frames of v1 with real cars, 182 vehicle boxes of 0.1 or more, the two new queries take 2, both under 0.17 as a
vehicle. "A house" or "a building" would take 5 and are not asked. The margin on the turret is thin (0.122 against
0.117): a larger area will bring more such boxes, and each is to be looked at.

### 58.5 The gate

The gate passes, 73 of 73 stages, on release `a19572f5b590` (`v2/docs/results/g3_test.json`); Python tests 299,
viewer tests 75. Two runs failed before it: the windows alone on the detector (58.4), then the fortification on F8
(58.2).

### 58.6 Open points

- The three turned views of the test area (headings 1 to 3) are of 4 Dec, before section 57's last changes and this
  section. They are not rebuilt: the centre, which holds the whole test area, is built in all four directions next.
- The gate has no openings at all; its few real ones would need to be placed by hand from photographs.
- The flag shows only in a build that has the Place de la Constitution's bastion.

## 59. The centre's first build, and fronts as the wall photos show them (6 and 7 Dec 2026)

Specs: [fronts](specs/fronts.md), [facades](specs/facades.md) ("Fronts as the photos show them"),
[scene](specs/scene.md) ("Fronts"), [layer 5](specs/layer-05-buildings.md).

### 59.1 The centre's first build

The centre (4.49 km², seven quarters and the test area, 9,461 buildings) was built in its first direction.

- **The machine.** The first run used every core and most of the memory of the owner's laptop ("try to leave some
  resources on my computer for me as well"). Builds now run at low priority with one or two workers
  (`V2_WORKERS`), and after a stopped build the pool's orphaned workers are looked for and ended.
- **A tile draws from its own part of a mesh.** Each tile projected every corner of every mesh of the area: three
  quarters of a tile's time in the test area, and growing with the area. A mesh now keeps its triangles' pixel
  boxes in a 512 px grid (`MeshIndex`). The tiles are the same bit for bit; bare trees 0.41 → 0.09 s a tile,
  buildings 0.43 → 0.19 s.
- **A big bare slope under a rock face is the face.** The railway's stone-clad embankment east of the Pulvermühl
  viaduct was drawn as a hatched meadow; steep ground the photo shows bare, joined to a face and 1,500 m² or more,
  is now part of the face (`cliffs.bare_slopes`).
- **The viewer's title** names the release's own area.

### 59.2 The owner's review

The owner, of the centre: "most of the buildings are the same from what I can see", "you have to be able to
recreate the exact building architectures", "the hotel de ville building is white and not like this at all", "I want
a true to reality design". Five places were named: two glass office buildings on the Boulevard Royal drawn as
rendered houses with shutters, a corner building with slate drawn down its wall, the Hôtel de Ville in ochre with
shop fronts, a tower in the park.

The cause is one rule for every wall (layer 5, A): a colour by the building's id out of thirteen, storeys of 3.6 and
3.0 m, a window every 2.7 m, shutters on 45% of houses. Only the roofs and the forty-odd landmarks came from
evidence.

**A wrong answer, corrected.** The owner was first told that the state's 3D model holds nothing about walls. That
was checked against v2's parsed records only. The download itself holds a photo for every wall: 29,554 sheets of
aerial photos and, for each wall polygon, its place on a sheet (CityGML `ParameterizedTexture`). v1 rendered with
them; v2 had read only the shapes. 93% of the commune's walls have one; in the test area 25,888 of 26,347.

### 59.3 What the photos can tell

About 10 cm a pixel, from the air. A large clear wall (the Hôtel de Ville, an office tower) reads well. An ordinary
house front is 60 to 100 pixels wide and blurred. A wall with a building close before it shows that building's roof,
a tree or a yard instead. Shade is blue-grey.

- Finding windows by code (dark rows and columns) failed even on clear walls.
- Measuring a colour by code is hazy (median saturation 0.04) and calls shaded walls blue (103 buildings in a first
  try). It is kept as a fallback, and only between plain renders.
- OSM does not help: of the centre's 9,461 buildings, 8 have a material, 8 a colour, 1,511 a number of levels.
- No open oblique imagery was found. (Corrected 24 Dec 2026: an open textured mesh does exist, the state's *Maquette 3D du
  Grand-Duché de Luxembourg*, CC0, from the aerial images of summer 2020:
  https://data.public.lu/en/datasets/maquette-3d-du-grand-duche-de-luxembourg/. How sharp it is over the city has not
  been measured yet.)

### 59.4 The fronts stage

`scene_fronts` (`v2/data/scene/fronts.py`): each wall's photo is straightened into the wall's frame, the walls that
were open to the camera are kept, and the best three walls of each building go on sheets, six buildings a sheet. A
vision model reads each building into fixed words: front (a palette facade), kind (house, modern, glazed, historic,
blank), storeys, the windows across one storey of a named wall, their form, shutters, and whether it is sure. The
readings are kept in `v2/data/structures/fronts_read.json`.

As for the roofs, a photo classes and counts and is never a colour or a picture: a wall still gets a palette colour
and the layout's rectangles.

What follows:
- **Layout.** Storeys fitted into the eave height of the wall they were counted on (a ground floor of 3.6 m or an
  equal share when the storeys are tall), the bay from the named wall's length over its windows, the window's size
  from its form. A glazed front has glass from post to post. A front read as blank has no windows. The rule's shop
  fronts are taken off a historic front.
- **Art.** The read colour; modern and glazed fronts with plain glazing in thin dark frames and no surrounds,
  cornices, quoins or shutters; ashlar on a historic front in sandstone. A read "cream" is a new, paler
  `facade_ivory`: the palette's cream was too yellow for it. Six more facades: ivory, beige, concrete, slate, dark,
  brick.
- Landmarks with their own entry and places of worship keep it.

### 59.5 The test area

| | buildings |
|---|---|
| in the area | 1,241 |
| put on sheets (182 sheets) | 1,089 |
| read and sure | 863 |
| read, not sure: the colour only | 226 |
| by measure | 94 |
| no front: the old rule | 58 |
| storeys believed | 664 |
| windows across believed | 811 |

Fronts: white 359, ivory 266, beige 212, grey 144, concrete 64, brick 35, sandstone 33, pale yellow 17, pink 12,
dark 12, rose 11, slate 8, others 10. Kinds among the sure: house 663, modern 123, historic 57, blank 12, glazed 8.

The Hôtel de Ville is now ivory, three tall storeys, seven tall windows across, no shop fronts.

The reading was done by eight readers in the working session, about 150,000 tokens each: 1.2 million tokens for
1,089 buildings. The centre has about eight times as many.

The whole test area was rebuilt in its first direction (43 stages). Tests: 306 pass.

### 59.6 Limits and open points

- **Shutters** cannot be told at this sharpness: unknown for 756 of the 863. Houses keep the old rule (45%).
- **Doors and shop fronts** stand on the rule's bays, and ground floors are often hidden in the photos.
- **Colour is coarse**: white, cream, beige, grey, sandstone, brick or a strong paint. Ornament is not read.
- The town is mostly white, cream and beige, as it is; the buildings now differ by storeys, windows and kind more
  than by colour.
- The corner building whose slate runs down its wall: the 3D model stores that sloping surface as roof. Not solved.
- The Boulevard Royal's glass buildings lie outside the test area: they change when the centre is read.
- The centre and the three turned views are not rebuilt with fronts. The centre in the viewer is the old rule's.
- From before: station canopies, footbridge arches, ink specks, hatching on steep ground.

## 60. Openings and dressings as the wall photos show them (7 Dec 2026)

Specs: [fronts](specs/fronts.md) rules 6 to 12, [facades](specs/facades.md) rule 11,
[layer 5](specs/layer-05-buildings.md), [scene](specs/scene.md).

### 60.1 The owner's review of section 59

The owner, of the test area rebuilt with the readings of section 59: "nope not correct, now that you have the
accurate descriptions, do everything right, color, windows, doors, roofs and so on"; and, with a photograph of the
Hôtel de Ville's front: "your hotel de ville is nothing like this", "just a sample".

The photograph shows white render, sandstone corner stones, window frames with flat heads above and pediments over
the entrance floor's openings, storey bands, a cornice on dentils, seven bays, two storeys over a stair. Section
59's Hôtel de Ville was ivory, with three rows of windows 1.1 m wide in bare wall. What section 59 read was too
little: a colour word, a count of storeys and of windows across one wall. The size and place of every window were
still a rule's, and so was every dressing (a pale frame round every window, corner stones on 35% of buildings and a
banded ground floor on 30% by the building's id, shutters on 45% of houses).

### 60.2 Windows from the photos

A detector that takes its queries as words (OWLv2, already on the laptop for the vehicle check; nothing downloaded,
nothing paid) finds the windows on a clear wall photo: on the Hôtel de Ville all of them, on all four walls. A new
stage, `scene_wall_photos`, writes the open walls' photos (3,511 walls of 1,075 buildings in the test area) and runs
it on them: 6,809 boxes in 27 minutes.

The boxes are set straight, wall by wall (`fronts.grid`): rows by height and size, each row with one sill, one head
and one width; strays dropped; gaps of whole pitches filled; columns shared between rows. A window in a stone frame
is boxed whole by some queries and by its glass by others: the difference above the glass is the *head*.

The Hôtel de Ville's front comes out as two rows of seven windows, 1.8 by 3.5 m, 4.06 m apart, each with a head of
1.5 m: as the photograph shows it.

| | test area |
|---|---|
| buildings with windows seen | 379 of 1,241 |
| walls with their own windows | 546 |
| windows seen | 4,747 |
| other walls of those buildings, laid out by the seen rows | 2,608 |
| buildings with a head over a row | 28 |
| doors moved under a seen column | 120 |

Measuring a frame's or a corner stone's colour from the same photo was tried (medians round the boxes, at the wall's
ends) and dropped: the boxes are not sharp enough to tell a 25 cm frame from the wall beside it.

### 60.3 The colour between the windows

With the windows known, a wall's colour can be measured where there is only wall. On a lit wall that measure decides
between the plain renders: 180 buildings. The Hôtel de Ville, read as "cream" in section 59, measures white.

### 60.4 The dressings, read

The seen walls of the 436 buildings with boxes went on 109 sheets, enlarged three times, and were read by five
readers in the working session (about 140,000 tokens each, 696,000 in all) into fixed words: wall, kind, trim,
frames, quoins, bands, shutters and their colour, balconies, ground storey, and whether each photo shows the
building's own wall. 380 were sure.

- 102 walls of 96 buildings show what stood in front of them (a roof with dormers, the house across the yard):
  their boxes are not used. Without this, a house would have had its neighbour's dormers for windows.
- Trim: none 127, sandstone 111, white 82, grey 57, red 3. Frames round the windows on 249, bands on 81, corner
  stones on 17.
- **Shutters: seen on 2, seen to be absent on 344.** The old rule gave them to 45% of houses.
- Ground storey: hidden 163, plain 148, shop 46, arches 16, stone 7.

Where a building's dressings were read, nothing is by its id any more.

### 60.5 The art

A window with a head: wide jambs, a frieze, a cornice slab. A grand front: sandstone corner stones long and short
in turn, frames, storey bands, a cornice on dentils. A base storey in ashlar where read or entered. Corner stones
are left off walls under 2.5 m (a pier 1 m wide was all stripes).

The Hôtel de Ville has an entry of its own in `landmark_styles.json`, from the owner's photograph: white, grand,
pediments over the entrance floor's heads, a stone base on the lower street.

### 60.6 Roofs and doors

- **Roofs** are from the orthophoto since 26 Nov (`scene_roofs`: slate in four shades, tile, flat grey, gravel,
  planted; 1,219 of 1,241 read). Nothing was changed. Not drawn: skylights, lead flats, a chimney's own colour.
- **Doors**: the photos are from the air and ground floors are hidden on 163 of the 380 read buildings. A door
  stays where OSM maps it or the rule puts it; on a seen wall it now stands under a real column of windows.

### 60.7 Limits and open points

- Two thirds of the buildings (862) have no wall clear enough for the detector. They keep section 59's reading, or
  the rule.
- The detector does not tell an arched opening from one under a pediment; arches are not drawn on houses.
- Pediments are drawn only where a building's own entry says so.
- Balconies are read (31 buildings) and not drawn.
- The Hôtel de Ville's stair is not modelled (its two lions stand, as monuments); its front faces away in the
  first view direction.
- A column the detector adds or loses shows as one window too many or too few on a wall.
- The centre is not rebuilt. The three turned views of the test area were, the same night (section 61).

## 61. A wall out of the sun keeps its colour (7 Dec 2026)

The three turned views of the test area were built after section 60 (44 of 44 stages each, 54 minutes each with two
workers). The Hôtel de Ville's front shows in the third of them (`heading=2`), and was held against the owner's
photograph: seven columns of framed windows in two storeys, flat heads on the upper row, pediments on the entrance
floor, the storey band, the toothed corner stones, the cornice on its dentils, the two lions before it. What the
photograph has and the map has not: the stair, the door in the middle bay, the chimneys and skylights.

One thing was wrong, and not only there. The front faces north-east: after about ten in the morning it is out of
the sun, and it was drawn beige. The light on an upright wall out of the sun (`sun.wall_shade`, section 36.2) was
warm, 1.15, 1.07, 0.96 of the ambient, chosen when the walls' colours were a cartoon's and a warm shade made them
friendlier. With the walls' colours taken from the wall photos, that light undid the reading: a white front
(247, 243, 233) came out at 163, 149, 128, and the beige and ivory fronts beside it within a few steps of the same
colour. A whole street seen from its shaded side was one tan.

`sun.wall_shade` is now 1.2, 1.17, 1.12: the tint of the day's sun itself (a white surface lit 1.20, 1.17, 1.10),
a little lighter than before. The white front out of the sun is 172, 165, 151: a white wall in shade, and unlike
its beige neighbour. Tried in the viewer on the square before it and on the streets south of it, against the old
value and against 1.1, 1.08, 1.05 (as neutral, but darker: the walls went grey).

The setting is read by the viewer only, but it lies in the light's `sun` group, which the tile stages are keyed on
(for `sun.wrap`): the four views of the test area were built again for it, their tiles the same as before.

## 62. A reader on the laptop (7 Dec 2026)

Specs: [fronts](specs/fronts.md) rule 13, [layer 5](specs/layer-05-buildings.md), [scene](specs/scene.md).

### 62.1 The owner's word

The test area's fronts were read twice by a vision model in the working session (sections 59 and 60): about 1.2
and 0.7 million tokens for 1,241 buildings. Asked whether the centre should be read the same way, at a quoted 5 to
6 million tokens, the owner: "this is not efficient".

The quote was also wrong. The centre has 3,864 buildings, not some 9,000, and the test area's 1,241 lie inside it:
2,623 are new. The objection stands whatever the number: the cost grows with every building, and the commune is far
larger than the centre.

So the readings are not repeated. What they said of the test area is in the repository
(`fronts_read.json`, `fronts_style.json`), and it is used a second time: as the examples a small model on the laptop
learns from.

### 62.2 What the laptop already sees

The detector that finds the windows (section 60.2) passes every wall photo through its vision tower before it
answers. `scene_wall_photos` now keeps what the tower sees: per wall, the mean of its patch tokens over the patches
that lie on the wall, 768 numbers (`vectors.npz`). It costs the detector's run nothing more.

A pilot on the test area's walls asked how much of the readings can be told from those numbers: a ridge classifier
per question, trained on four fifths of the read buildings and asked about the fifth, five times over, a building's
walls kept together.

| question | right | by always giving the commonest answer |
|---|---|---|
| does the photo show the wall itself, or what stands before it | 0.88 | 0.82 |
| the kind (house, modern, historic, glazed, blank) | 0.83 | 0.76 |
| a trim round the windows, or none | 0.75 | 0.66 |
| the trim's colour | 0.5 to 0.6 | 0.5 |
| the wall's colour | 0.4 | |
| bands between the storeys | a "yes" right half the time | |

The first three are worth asking. The trim's colour is not: neither the vectors nor the colours measured round the
windows tell sandstone from grey or white. The wall's colour is measured in the photo already (section 60.3). Bands,
balconies and the ground storey had too few cases, or came out no better than the commonest answer.

### 62.3 The reader

`v2/data/scene/reader.py`, trained with `python -m v2.data.scene.reader train test`; the model is 42 KB in the
repository (`fronts_reader.npz`). To know which wall photos a reading was of, `fronts_style.json` now lists them
per building (`shown`).

How far an answer is believed is measured, not assumed. Every read building is asked once by a model that never saw
it; for each answer, the lead over the next answer from which it was right nine times in ten (on fifteen cases or
more) is kept with the model. Below that lead the answer is given as unsure; where no lead reaches it, never as
sure.

| question | answer | given | rightly | sure on | right there |
|---|---|---|---|---|---|
| own wall (569 walls) | yes | 455 | 0.94 | 455 | 0.94 |
| | no | 114 | 0.66 | 54 | 0.91 |
| kind (846 buildings) | house | 697 | 0.86 | 631 | 0.90 |
| | modern | 113 | 0.68 | 34 | 0.91 |
| | historic | 33 | 0.58 | never | |
| | blank | 3 | | never | |
| frames (374 buildings) | yes | 235 | 0.83 | 141 | 0.90 |
| | no | 139 | 0.63 | 45 | 0.91 |

How the build uses it, for a building without a sure reading:

- A wall's seen windows are dropped only where the reader is sure the photo shows another building.
- The kind is taken from the reader where it is sure, and only where the first reading gave none it was sure of.
- Where windows were seen, the frames are drawn or left out as the reader says, sure or not (the alternative is the
  rule, which is right less often). The trim's colour is a rule by the wall's colour: sandstone on white, ivory and
  beige render, white paint on the others. That is the commonest pairing in the readings, right in about six of
  ten.
- Bands, corner stones, shutters, balconies and a stone ground storey are not drawn on such a building: nothing on
  the laptop can tell them, and a guess is what the owner objected to.

A building with a sure reading keeps it untouched.

### 62.4 The rule, as often as the readings

Where no window was seen, the dressings are still a rule by the building's id. Its shares were guesses (frames and
bands on every house, corner stones on 35%, shutters on 45%); they are now what the 275 sure readings of houses
found: frames on 75%, bands on 20%, corner stones on 6%, shutters on 1%. Churches, the grand fronts and buildings
with an own entry keep theirs.

### 62.5 The test area, built again

44 of 44 stages. Nearly every building with seen windows there has a reading, so the reader changes little: 5
buildings dressed by it, 161 kinds from it, and the rule's new shares on the houses nobody saw. Looked at in the
viewer at three times the size, on the streets behind the Hôtel de Ville and round the Place d'Armes: no shutters
or corner stones on the unread houses, the read fronts as before.

The centre is where the reader does its work. It is built with it next, on the laptop, with no tokens spent on
reading.

### 62.6 Limits and open points

- A "yes" to frames is right in about five of six, a "no" in about two of three.
- The trim's colour on a building the reader dressed is a rule, right in about six of ten.
- A historic front is never recognised for sure; such a building is drawn as the first reading or the rule has it.
- The reader learned from 436 buildings of one district. Other districts' houses may differ; a few hundred more
  readings from elsewhere, once, would be the way to widen it, not a reading of every building.

## 63. The colour of a building nobody read (7 Dec 2026)

Specs: [fronts](specs/fronts.md) rules 5 and 13.

### 63.1 What the centre's first pass showed

The centre's wall photos went through the detector (11,035 photos of 3,427 buildings, 19,132 boxes, 90 minutes),
and the fronts were decided: 1,143 buildings with their windows seen (1,538 walls, 12,078 windows), 770 dressed by
the reader, 1,878 kinds from it. And 1,366 of the centre's 3,864 buildings concrete grey.

That was not the reader's doing. A building that was never read got the plain render nearest to its measured
colour (section 59), and a wall in shade measures dark and blue. In the test area only 94 buildings were decided
that way, and it did not show; in the centre 2,564 are. Held against the readings, on the test area's 869 read
buildings:

| a building's colour by | right | far from the read colour (over 60 in the palette) |
|---|---|---|
| the nearest plain render to its measure (until now) | 0.21 | 0.35 |
| plain white for every building | 0.36 | 0.14 |
| the reader, of its measure | 0.50 | 0.13 |

The build was stopped before its drawing began.

### 63.2 The reader's fourth question

The reader (section 62) is asked a fourth question: which colour would a reading have given this building. It is
asked of the measured colour (thirteen numbers: the photo's colour, the same without its haze, its chromaticity,
how warm it is, its share of dark), not of the detector's vectors, which add nothing here. The examples are the read
colours of the test area: the reading of the dressings where it is sure, else the first. A colour read on fewer
than fifteen buildings is no answer of its own (it counts as the commoner colour nearest to it): the reader answers
white, ivory, beige, grey, ochre or brick.

It learns what the rule could not know: that a light, bluish measure is a white wall in shade.

The colour between the windows of a lit wall (section 60.3) was held against the readings too, on 174 buildings:
right for 0.52, and never far off. It stays as it is.

The centre's fronts, decided again:

| | before | now |
|---|---|---|
| white | 1,180 | 2,080 |
| ivory | 308 | 561 |
| beige | 265 | 501 |
| grey | 391 | 298 |
| concrete | 1,366 | 8 |
| ochre, brick and the other read colours | 143 | 205 |

### 63.3 Limits

- Half the unread buildings get the colour a reading would have given them. Most of the misses are between white,
  ivory and beige, which lie close together.
- The reader says white more often than the readings did (56 against 36 in 100 on the test area): where it cannot
  tell, white is the likeliest. The centre is drawn whiter than it is.
- A painted front (pink, rose, blue, butter) is never found by the reader: too few were read to learn from.

## 64. Painted from the photos: a sample of the square (23 Dec 2026)

**Asked.** The owner: "I want to redo a sample part of the map to make it close to reality as possible. 1- do a review of
what we already have 2- look at why I do not like the current result 3- apply the change and one shot it."

**Review.** The state model's photos were rendered from the map's own camera and laid beside the drawing, same place, same
pixels. The shapes agree. The surfaces do not: a photo was used to class and to count, and what it showed was thrown
away. The Cercle's hall windows and loggia were a house's window grid, a brick front flat pink, a sandstone front cream,
every roof one slate; zinc, glass roofs, rooflights and terraces were missing. A two-pixel near-black outline and
near-black shadows added the look of a cartoon.

**Changed** (`specs/photo-paint.md`), in a new small area, `square` (Place Guillaume II, 190 x 230 m):
- walls and roofs painted from their own photos, cleaned of haze, shade and trees, flattened into patches;
- 31 fronts surveyed by eye off the straightened photos (windows, arches, shops, cornices, corner stones); the other
  walls take the detector's boxes as they are, and nothing is filled in by a rule;
- a thinner, softer outline, lighter shadows, and the square's paving in pale stone.

**Checked.** All 45 stages build; 321 tests pass (6 new). Seen in the viewer at zoom 1.2 and 3, at 13:00 and 22:30, beside
the photo render: no tile missing.

**Not right yet.**
- Ground floors behind trees and stalls are drawn plain: `unseen` in the survey says where.
- A front without a survey is soft close up (the brick house's middle bay and the cream house beside it; houses west of
  the Hotel de Ville). Small specks stay on some roofs.
- Only heading 0 is built. 52 of the area's 284 walls at its cut edge had no detector findings to reuse.
- The survey by eye does not scale to the commune. The paint does: it took 21 s for 267 buildings, without a reading.
- The gate's checks have not been run on this area.

### Second round, the same day: drawn, not photographed

**Asked.** Shown the first sample, the owner chose a mixture of two answers: "Closer, refine first" (fix the soft fronts
and the roof specks) and "Too much like a photo" (keep the real colours and windows, flatten walls and roofs into
cleaner drawn surfaces).

**Changed.** A surface is one flat colour, its most common one; what is kept on it (rooflights, glass, zinc, terraces) is
a clean shape, a true rectangle where it nearly is one; the slates' courses are drawn again, faintly. The surveyed
fronts went from 31 to 53, the brick house's bay and the cream house among them.

**Found on the way.** A wall's triangles were taken for separate surfaces (a rounded normal times a national coordinate),
so a flat wall had streaks. A wall's colour was sampled from its whole photo sheet, the roofs standing in front of it
included, which turned a brick front beige and a yellow one grey; it now comes only from the pixels the map sees.

**Checked.** 45 of 45 stages; 323 tests pass; seen at zoom 1.2 and 3, at 13:00 and 22:30, no tile missing.

**Not right yet.** Fronts nobody surveyed keep only the windows that are clear in the photo (the peach house at the right
edge lost its arches). On the Cercle, one dormer is too white and three have no proper window. Hidden ground floors are
still drawn plain. The gate's checks and the turned views are not run.

### Third round, the same day: the leftovers

**Asked.** "Fix the leftovers first": the peach house's arches, the Cercle's dormers, the unmeasured houses at the edges.

**Changed.** 26 more fronts surveyed, 79 in all. Two flat pieces of one wall with the same size are told apart by where
they start (`at`). A great gable that is no wall of its own in the model (the Cercle's, the peach house's) has its window
from the wall below it, set back (`out` below zero) and above its top.

**Found on the way.** The Cercle's white dormer: its front lies within 0.25 m of the facade's plane, so it was raised
with the shaded facade and burnt out. A light patch on a wall is now at most 1.06 of the wall's own colour, and one that
covers most of its wall is the wall. A wall of few pixels takes mostly its building's colour.

**Checked.** 45 of 45 stages; 324 tests pass; seen at zoom 1.2 and 3, at 13:00 and 22:30, no tile missing.

**Not right yet.** Small pieces of back walls between roofs are plain. Hidden ground floors are a guess. One arch of the
peach house lies over the joint of its two pieces and has a flat head. The Cercle's first and last great gables are
greyer than the others. The gate's checks and the turned views are not run.

### Fourth round, the same day: a metal roof, and the other three sides

**Asked.** "Do option 2" (the three turned views of the square) "and this roof does not seem right" (the rounded metal
roof behind the Cercle).

**The roof.** It is polished sheet metal in some four hundred flats, and each had taken what it mirrored for its colour.
It is now one drawn shell (`landmark_styles.json`, `clad` with a `shell`; layer 5's spec).

**The turned views.** Built with `V2_HEADING` 1, 2 and 3. 56 more fronts surveyed, 135 in all.

**Found on the way.** Seen from behind, walls were dark blue, teal or brown and north roofs near black: the photos'
morning shade. In the area's photos a north or west wall has some 55 % of the light of a sunny one, a north roof some
45 %. A building's colours now come from all four sides at once, and a shaded side is given back what the shade took
(spec, rule 4). The front view changed with it, a little.

## 65. Reading the fronts without a hand (23 Dec 2026)

**Asked.** "Build the pipeline for an accurate replicating the 3d version of the city fully that can be reliable and
have no mistake (with guard rails and tests)"; rented hardware once the test area is approved.

**Measured first.** Against the 137 surveyed wall pieces (1,105 openings) the detector in use found 24 % of the openings; 90 %
of what it drew was there.

**Built.** The front reader (`specs/front-reader.md`): a small network taught on the survey, run in numpy; stage
`scene_openings`, a record for every wall; stage `check_openings`, the guard rails; tests.

**Its card, on buildings it was not taught.** Openings in view: 76 % found, 78 % of its findings right. All openings,
those hidden by trees and later work too: 72 % and 74 %. On the 36 of 137 fronts it is surest of: 90 % and 90 %
(88 % and 86 % with the hidden ones counted). Only readings that sure are drawn.

**On the square.** Of the 341 walls in view that were not surveyed: 12 read, 103 blank, 226 unsure and on the list. So a
third is settled without a hand. That is too little for the city: the reader needs to be better before it is let loose.

**Found by the guard rails.** The painted area had lost every entrance mapped in OSM (kept now); a window read off a
slanting wall (now dropped).

**Still failing in gate G0 on the square**, which had never been run there: F30 (8 surveyed openings the ground covers
or leaves hanging), F8 (93 buildings with no door on the street: none is known, and none is invented), F28 (landmark
descriptions; the cathedral is cut by this area's edge), GC2 and G4 (ground cover and tram connection). The last three
look like the edge of a small area; to be confirmed on the test area.

### The second reader, the same day

The network now also sees what a large ready-made vision model's tower makes of the photo (spec, rule 2). On the same
held-out buildings: openings in view 80 % found and 82 % right (76 and 78 before); fronts read at 90 %: 69 of 137 (36
before). With hidden openings counted: 76 % and 76 % over all fronts, 88 % and 86 % over those 69.

On the square, of 341 walls in view and not surveyed: 23 read, 111 blank, 207 unsure. A sample of 30 of the unsure
shows why: on most, the photo holds a neighbour's roof, a tree or a scaffold, not the wall. By what is seen on the map
the unsure walls are 7 % of the wall in the front view and 16, 19 and 14 % in the turned ones; walls marked hidden
15 to 22 %; the survey 51 to 71 %.

For a quarter without a survey the held-out figure is the guide: about half the fronts, with some 60 % of the
openings, would be drawn without a hand. The look takes about a second a wall on the laptop (576 walls, 580 s).

**Outside the square.** Forty walls of over 40 m2 drawn at random in the test area, none of a building of the square,
judged by eye beside the reader's boxes (so not blind). Read 10, unsure 24, blank 6. On the 10 read: about 78 of 81
boxes right (one door taken for a window among them), two or three openings missed. Of the 6 blank at least 4 are photos
of something else, so "blank" says only that nothing was found. The sureness carries over; the share read, a quarter,
is lower than on the surveyed fronts, which were picked for being seen on the map.

### The test area, first look

The reader settled 642 of the 5,957 walls looked at and not surveyed (11 %), left 3,813 unsure, and found nothing on
1,502. `check_openings` stopped on four walls where a row's common width ran close windows together; fixed. Trusting
single windows on unsure walls was measured on the held-out fronts and rejected: right on 78 %.

Seen on the map, colour mattered more than windows: whole streets were dark grey, brown or green. The photos' sun was
taken to stand south-east and stood nearly south, and shade thrown by neighbours, trees and the valley was read as the
houses' colour. Median lightness of the walls by the way they face, three quarters of the area: 0.54 to 0.80 before,
0.78 to 0.82 after. The build now stops when that spread passes 0.1.

## 24 Dec 2026: the art style

The owner: "our version does not have an art style to it. if ours is not artistic what is the point?" Six directions
were drawn from the map's own layers; the owner chose "sunny poster and blue hour for the night". It is in the viewer
now (`specs/art-style.md`), for every area and with no rebuild of the tiles: a travel poster in a few inks while the
sun is up, the blue hour with lit windows and lamps after it, a rose dusk between. `?off=style` shows the plain look.

With it came street life (`v2/layers/streetlife.py`): in `square`, 21 of the 24 cafés OSM lists with seats outside
have their terrace (141 tables; three had no room), and 87 metres of awning hang over surveyed shop fronts. The number of tables,
the colours and which shops have an awning are by rule. Balconies are not added: nothing we hold says where they are.

Known: from 9 degrees of sun down the poster gives way to the blue hour, so a low winter sun's last hour is rose;
the test area's own release was built before the street life and has none yet.

The same day, on the owner's choice "balance colours, then test area": with one pair of inks for all walls, a view
against the sun was all red and one with it all cream. A wall now takes one of eight pairs by its real colour
(`gl/style.ts` WALLS, wallFamily), the rock shows its beds in full sun, and names are light on the dark at night.

Later that day the owner named the pick as numbers 4 and 3: the sunny comic replaced the poster by day (real colours
made vivid, warm sun, blue shade, blue slate, bold ink lines). The eight pairs of wall inks went with the poster.

25 Dec 2026: the test area's front view is redrawn (47 of 47 stages) with the stronger source colours, terraces and
awnings. The owner's six places were looked at again and are clean. Two faults of the style were put right by rule: a
colour that is strong already is no longer made stronger, and a slope of ground is not scribbled over with lines.

Later on 25 Dec, "fix blank fronts first": of the 110 large street fronts listed blank, 32 were churches' walls whose
windows are on the joined wall (a false alarm), 15 are bare for a reason (13 blank in their photos, 2 fortifications),
3 are strips over a lower roof, and the others were the rule's own gap: rows seen on another wing, storeys counted from
under the ground, set-back top floors. Rule 38 (specs/facades.md) gives those typical windows from where the wall comes
out of the ground, on 687 walls of the test area in all. Z6 now stops the build, at 0.

The test area's data checks (32 of 32 stages) and front view (47 of 47) are rebuilt with rule 38. Four of the formerly
blank places, the owner's six and two at night were looked at close up. Still open: a wall shared with a neighbour is
left bare over its whole height, however low the neighbour is, and Z6 does not count it. 264 such walls (5 m or longer)
show 40 m2 or more bare above the neighbour, 49 of them 100 m2 or more; the largest is at 68583,32320. Many gables like that are
blind in reality, the long ones probably not. Some dormers have no window either, where one does not fit the front's
outline (rule 13).

"Fix bare walls first" (the owner, 25 Dec 2026): rule 39 (specs/facades.md) gives a shared wall 12 m or longer windows
on what shows of it over a lower house, 78 walls of the test area. Narrower ones are gable ends and stay bare. Z7 stops
the build on a long one that is still blank; it stands at 0.
The test area is redrawn with it (32 of 32 and 47 of 47 stages); twelve of the changed places and the owner's six were
looked at close up. Still plain by the rule: shared walls under 12 m, among them a tall windowless house at
61958,33203.
