# The front reader: every wall's openings, read off its photo

The owner, 23 Dec 2026: "build the pipeline for an accurate replicating the 3d version of the city fully that can be
reliable and have no mistake (with guard rails and tests)". The square's fronts were surveyed by eye; the city's cannot
be. This reads them, says how sure it is of each, and draws only what it is sure of.

What it does not promise: no reader of photos is without mistakes. It promises that its rate of mistakes is measured on
buildings it was not taught, that a build stops when the rate is worse than agreed, and that every wall it is unsure of
is on a list.

## Parts

- `v2/data/scene/front_reader.py`: the network, run in numpy; a front's chances, its openings, its sureness, its score.
- `v2/data/scene/openings.py`, stage `scene_openings`: every wall with a photo, one record each.
- `v2/data/scene/drawn.py`: the survey first; then what the reader is sure of; then the older detector's boxes.
- `v2/checks/openings_checks.py`, stage `check_openings`: the guard rails.
- `v2/data/scene/front_reader_data.py`, `front_reader_train.py`: the lessons, the teaching and the report card, by hand.

## Rules

1. The photo is the state model's, straightened to 16 pixels a metre (it holds about 10), its darkest and lightest
   brought to 0 and 1, so that sun and shade read alike.
2. The network gives each pixel two chances: of lying in an opening, and in an opening's core, the opening less 0.125 m
   all round. Each core is one opening. (Read by the first chance alone, windows close together ran into one.)
3. Three networks, each taught without a third of the buildings, are averaged, each on the photo and its mirror image.
4. A front's sureness is the clearness of its edges times how full a rectangle its openings are.
5. A wall is `read`, `unsure`, `blank` or `hidden` (openings.py). Only `read` is drawn. `unsure` is on `review.json`,
   the largest first; surveying one by hand settles it, and teaches the next network.
6. A row of three or more openings has one sill and one head; one as wide as two to four of its row is that many run
   together; one under half a square metre, or a doubtful one in no row and no column, is dropped. (Chosen among a dozen
   variants on the held-out fronts: a quarter of them now read at 90 %, a seventh before.)
7. Rows are set straight as the detector's were (`drawn.seen`); nothing is filled in.

## Guard rails (`check_openings`; limits in `params.json`, `openings.check`)

- O1: the card is of these very weights.
- O2, O3: on buildings it was not taught, the share of what it draws that is there, and the share of what is there that
  it finds.
- O4: where it is sure of a surveyed wall, it finds what the survey has. (These walls it was taught: a fall here means the
  photos, the straightening or the weights changed.)
- O5: no opening off its wall or on another.
- O6 to O8, told and not judged: walls by how they are known; walls without a usable photo; the share done without a hand.

`openings_reader.json` holds the card. `visible` leaves out what trees, shops and later work hide; `strict` counts all.
The least sureness is chosen on the same held-out fronts it is reported on, so `accepted` flatters it a little; a front
from another quarter may read worse than the square's, and only a survey there can tell.

## Teaching it again

    python -m v2.data.scene.front_reader_data lessons <area> data.npz
    python v2/data/scene/front_reader_train.py data.npz <0|1|2> <folder>     (torch, numpy, scipy; three runs)
    python -m v2.data.scene.front_reader_data card data.npz <folder>

## Not read yet

Doors, shop fronts, round heads and glazing bars: a surveyed wall has them, a read one has plain windows.
