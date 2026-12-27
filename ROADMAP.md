# Roadmap

What comes next, as of 27 December 2026. Why things are as they are: [v2/docs/HISTORY.md](v2/docs/HISTORY.md). The plan
and its principles: [PLAN_V2.md](PLAN_V2.md). Version 1's old plans: [docs/archive/v1](docs/archive/v1/README.md).

## Where we are

| | State |
|---|---|
| **Version 1** | Live on [isometric.lu](https://isometric.lu): summer, by day. Kept as it is until version 2 replaces it |
| **Version 2, test area** (Grund, Pfaffenthal, the Bock, the old town's edge) | Drawn, and approved by the owner on 25 December 2026 |
| **Version 2, whole city** | Its data is built and passes every check. Not drawn yet |

## Next: the whole city

1. **Make the viewer fit a city.** Shadows, windows, traffic and the tiles' index are loaded whole today; they have to
   follow the view. Shadows alone would take about 3.4 GB of graphics memory
   ([details](v2/docs/ARCHITECTURE.md#what-the-whole-city-still-needs)).
2. **Make the long run safe.** Drawing that is cut off goes on where it stopped; the rented machine finishes without
   the laptop, keeps its results, and deletes itself.
3. **Redraw the test area** with the newest code (its drawing is of 25 December, before the last colour fixes) and run
   gates G1 and G3.
4. **Draw the city's front view** on a rented machine. Projected from the test area: about 16 hours, about $9 for the
   drawing and up to $20 with joining and checking, about 91 GB.
5. **Choose the hosting** (Cloudflare R2 is planned) and upload the release.
6. **Look for faults over the whole city,** and mend them by general rules.
7. **The three turned views,** priced on their own.
8. **Launch:** version 2 on isometric.lu, version 1 kept at `/v1`.

Steps 4, 5, 7 and 8 need the owner's yes, those that cost money to a stated price.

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
