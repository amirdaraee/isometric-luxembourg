# Roadmap

What comes next, as of 30 December 2026. Why things are as they are: [v2/docs/HISTORY.md](v2/docs/HISTORY.md). The plan
and its principles: [PLAN_V2.md](PLAN_V2.md). Version 1's old plans: [docs/archive/v1](docs/archive/v1/README.md).

## Where we are

| | State |
|---|---|
| **Version 1** | Live on [isometric.lu](https://isometric.lu): summer, by day. Kept as it is until version 2 replaces it |
| **Version 2, test area** (Grund, Pfaffenthal, the Bock, the old town's edge) | Drawn, and approved by the owner on 25 December 2026 |
| **Version 2, whole city** | Front view drawn, archived and read back from private R2. Layer checks failed. Further validation and architecture corrections remain open. |

The [private front guide](v2/docs/PRIVATE_FRONT.md) records the current R2 receipt,
download steps and survey coverage. The approved test area remains unchanged.

## Next: the 3D city light enough for people's devices

The owner on 31 December 2026, of the 3D city on their laptop: "we need a step to optimize performance as well, this is not
runnable on peoples devices". It comes before more detail and before launch ([three-viewer.md](v2/docs/specs/three-viewer.md)).

Known on 31 December 2026: a view draws 3 to 6.5 million triangles; traffic makes the page draw again up to 60 times a second; a dense
screen is drawn at up to twice the size each way (four times the pixels); up to 768 MB of textures and blocks are kept beyond those in
view; timetable, streets and index are some 24 MB to download before the traffic starts. No phone has been tried.

Done on 31 December 2026 (rules 16 and 17 of the spec): the page rests when left alone, opens once on a whole picture, has stand-ins for what has
not arrived, and draws fewer pixels where a device cannot keep up.

The owner's own window (2552 x 1321, dense screen, winter), moved by hand; "even on laptop is too heavy" was said of the left column:

| Scale | Before (pictures a second) | Now |
|---|---|---|
| 0.043, the whole city | 11 | 66 to 71 |
| 0.1 to 0.14 | 3 | 45 to 59 |
| 0.2 to 0.25 | 6 | 41 to 57 |
| 0.29 | not measured | 32 to 54 |
| 0.5 | 9 | 52 to 65 |

Graphics memory went from 1 to 6.5 GB to 0.3 to 1.1 GB. "Before" moved the map by script, "now" by pointer (`scripts/three_hand.mjs`). A still map with traffic
keeps the graphics chip busy for a quarter to a half of the time.

How long the view takes to be sharp after a move, in the same window ("takes so long to load the part that user is viewing"; `scripts/three_fill.mjs`, files on
the same computer, seconds; what stands in is there at once):

| Move | Before | Now |
|---|---|---|
| Zoom in from the districts to the streets | 4.6 to 4.8 | 1.0 to 1.4 |
| The next quarter | 1.5 to 1.7 | 0.5 to 0.9 |
| Across the city | 2.9 to 3.0 | 0.8 to 0.9 |
| Zoom out to 0.3 | 3.9 to 5.2 | 1.6 to 1.7 |
| Out to the districts | 2.0 | 1.0 to 1.3 |

On a line of 20 Mbit/s the same views take 15 s and more: the files are too many and too large for it (a view is 10 to 50 MB).

Still to do, in this order:

1. **A real phone.** A slower graphics chip cannot be imitated (`scripts/phone.mjs` serves the built page to one and writes down what it tells).
   An iPhone may close the page for its memory.
2. **Less to fetch.** A view in one file for each quarter instead of hundreds, smaller numbers for its triangles; needed before it is published.
3. **Memory.** Find what the 340 MB of arrays are; the traffic's streets by place.
4. **A quicker opening on a phone.** The page's code built and packed (3.8 MB as served now), fewer shadow pages (about 5 MB), smaller height boxes.
5. **Cars sooner.** They come some 40 s after the start on the imitated phone, all at once.
6. **Windows on the far view's fronts**, drawn by the shader, so that it can be used sooner without being seen.
7. **A cheaper still picture:** only what moves drawn again, not the light and lines of the whole map.

## Next steps for the city

1. **Finish validation and save the results.** Preserve the private front view and approved test release.
   Save each report to R2. At worker shutdown, record completed, failed and unfinished checks separately.
   Confirm deletion and reconcile spending. Resume unfinished checks from verified inputs.
2. **Test parallel processing.** The current renderer splits tiles across local CPU processes. The city worker
   runs stages sequentially. Implement separate resumable jobs before scaling out. Start on the square, then
   test a dense city sample. Compare one worker with parallel jobs using identical inputs and check limits.
   Measure elapsed time including transfers, peak memory and total cost. Verify that retrying an interrupted
   job produces the same tiles and check results. Use extra servers only when faster within the approved
   rate, combined budget and deletion deadlines. Include all concurrent rentals in the cost estimate.
3. **Run independent work in parallel.** These are workstreams, not a requirement to rent five machines.
   Each reads the same frozen candidate and writes its own versioned results to private R2. Record the input
   and code hashes, job scope and verified output checksums. Retry only missing or invalid work.

   | Workstream | First task |
   |---|---|
   | Geometry | Trace 83,053 depth mismatches to their source. Compare imported building tiles with the city buffers. |
   | Transport | Investigate five crossings and 25 bridge approach samples together. Some share a road segment. |
   | Architecture | Check the 19 upper-wall candidates on 11 buildings against the private OBJ, then revisit the 267 segments with limited evidence. Compare landmark silhouettes, roofs, façades, entrances and night windows with available evidence. Track uncertain cases separately. |
   | Visual checks | Test GPU support and compare detections with the CPU baseline before assigning batches to a GPU. |
   | Viewer | Measure startup, network transfer, memory and frame times on desktop and real phones. Test traffic and tile index loading. |

4. **Combine and verify the corrections.** Fix general rules in source data or drawing code. Preserve the
   approved test area. Rebuild affected tiles, neighbours and dependent stages including zoom levels,
   lighting and buffers. Reuse unchanged output only where equivalence is verified. Run full G1 and G3
   against the combined candidate with unchanged thresholds. Repeat the architecture audit and device tests.
5. **Deliver privately.** Verify the new archive, resumable download and viewer before switching the preview.
   Keep the previous archive available for rollback. Resolve licensing before any public release.
6. **Optional turned views and launch.** Quote the three other headings separately. Merge and publish only
   on the owner's instruction. Keep version 1 available at `/v1` when version 2 launches.

## Known faults of version 2

- **Colours read wrongly,** by building number in the test area: 6165 and 8817 (dark glass offices painted white and
  light grey), 6628 and 9175 (a cream and a pale house painted brown).
- **Guessed windows:** where no photo shows a wall well, its windows are typical ones, not the real ones.
- **Bare walls:** a wall shared with a lower neighbour is bare if it is under 12 m long.
- **The test area's turned views** were of 7 December and are no longer on disk, so turning the map does not work there.
- **Licences to settle before launch:** the city's tree register and its list of road works state none
  ([DATA.md](v2/docs/DATA.md)).
- **Not measured:** speed on a real phone, and loading over the internet.

## Ideas

From the owner, not planned yet: hidden surprises round the map; showing height above sea level; more events
(Halloween among them); clouds at the map's edge in version 2; a historic mode; planes from Findel, which version 1 has
behind a switch.
