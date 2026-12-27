# How version 2 came to be

The phase reports in one page, so that nobody has to read some 90,000 words to know what was tried and why it was
kept or dropped. The reports stay as the dated record; section numbers (§) are those of
[PHASE3_REPORT.md](PHASE3_REPORT.md). The owner's decisions, in their words, are in
[DECISIONS.md](../../research/v2/DECISIONS.md).

## The road so far

| When (2026) | What | Outcome | Record |
|---|---|---|---|
| 9 Nov | **Phase 0, foundation:** build graph, data, scene, checks, specs | gate G0 passed on the test area and the commune, $0 | [PHASE0](PHASE0_REPORT.md) |
| 9 Nov | **Phase 1, code layers:** every layer drawn by code, the WebGL viewer, traffic on the real graph | gate G1 passed on the test area, $0 | [PHASE1](PHASE1_REPORT.md) |
| 9–10 Nov | **Phase 2, the bake-off:** all code (A), AI materials (B), AI buildings (C) | A chosen, $3.72 | [plan](PHASE2_REPORT.md), [quotes](PHASE2_QUOTE.md), [results](PHASE2_RESULTS.md) |
| 10–13 Nov | Tunnel view; landmarks cut open; the cathedral's painted interior; churches by rule | kept | §4, 5, 9–11 |
| 21–23 Nov | **Paint trials:** version 1's painted look put onto version 2's exact shapes; the whole test area painted | worked, set aside on 26 Nov for the code art | §12–27 |
| 23–26 Nov | Ground, asphalt, crossings, trees by species, a cartoon look, cliffs, river edges, evening light | kept | §28–39 |
| 27–30 Nov | Review notes in the viewer; bridges' legs; flat roofs; twice the detail; one merged tile set | kept | §40–48 |
| 1–4 Dec | Timetabled buses, lights, moving water, bare trees, events, building sites, statues, live weather, furnished cutaways, four views, birds, parked cars, sound, landmark boxes | kept | §49–57 |
| 5–7 Dec | The centre's first build; fronts read from the state's wall photos; a reader that runs on the laptop | the houses were still too alike | §58–63 |
| 23–25 Dec | **The buildings painted from their own photos;** the front reader; the art style | the test area approved on 25 Dec | §64, 65 and after |
| 25–27 Dec | The whole city's data: wall photos read on a rented graphics card, the scene built | gate G0 passed on the commune | [results](results/g0_commune.json) |

## What was tried and dropped

- **AI-made materials for roofs and walls** (B): they repeated as grids and held painted shadows, which the gate forbids.
- **AI-painted buildings** (C): the pilot failed its checks (2 of 16 paintings passed).
- **Fronts painted straight on, then put back on the wall** (C4): the lines stayed straight, but it looked plainer than code.
- **Asking an image model for even light:** it paints light whatever it is asked (§14–17).
- **A painted test area** (§26): sharp and rich, but the owner chose the code's own cartoon look.
- **Reading every building with a large vision model:** too costly for a city. A small reader on the laptop took its place (§62).
- **More lessons for the front reader** (24 Dec): 176 fronts in place of 137 did not make it better; the old weights stay.
- **A travel poster as the day's style:** built and replaced the same day by the sunny comic.

## What it taught

1. A result that is wrong is mended in the layer or the data that made it, never on the picture.
2. When the owner points at one fault, it is one of a kind: find the rule, add a check, run it over the whole area.
3. Each part can pass its own check and the whole still make no sense; hence the checks of `sense.md`.
4. An eye that sees the answer first is too kind. Readings are judged blind or on buildings that were not taught.
5. Look at a sample close up before showing it.
6. A setting that touches the drawing's code redraws everything. Change it before a long run, not after.

## Money

All spending is in the ledger (`python -m v2.ledger.ledger status`; [ledger.md](specs/ledger.md)), under a cap of $100
for the whole of version 2. The rented runs of 25 and 26 December (reading the city's walls, $3.19; the drawing's
speed test, $0.28) are not in the ledger yet.
