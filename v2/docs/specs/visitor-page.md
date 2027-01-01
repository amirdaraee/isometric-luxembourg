# The visitor's page

`three.html` as everybody sees it (`v2/web/src/visitor/`). The owner, 31 December 2026: "redesign UI for the final user, not too much control for them"; asked, they chose the time of day, and the weather and season;
search, zoom, turn and sound are always there. No menu of places, no look inside buildings.

1. **Two pages in one.** Without a word in the address it is the visitor's. `?owner` (or `?review`) brings the panel with every switch, the tilt's slider, the tunnel view (also X held) and the cutaways. `?noui` has
   neither. Today's flat viewer (`index.html`) is unchanged.
2. **Find** (`search.ts`). Every name the map has, once: streets, quarters, landmarks, small places, and the extras' petrol stations, gardens and public places; also a landmark's local name; without accents or
   capitals. The names load when the field is first used. A choice carries the view there, over a long way out a little and in again, and opens a landmark's card; its place is then the middle of what the card leaves.
   It is marked by a sign on a stick, whatever stands before it, until the field is cleared.
   Nothing found is said, with what to try.
3. **The day** (`sky.ts`) is the page's one bold thing: a strip of the day's own sky, midnight to midnight, with the sun (by night the moon) on its way over it. Colours and heights are the sun's for the date shown, so
   a winter's day is short and low. "Now" leads back to the clock.
4. **Weather and season**, each "As it is now" or picked. A season picked is a day in its midst (22 April, 12 July, 18 October, 17 January), so the sun stands as it then does, and that day's events are shown.
   Both are kept in the address.
5. **The hand**: the map is an inked comic, so its controls are flat shapes with a firm outline, in Gabarito. By night they are dark. No shadow, no second decoration.
6. **Words**: nothing of how the map is made. The pointer tells a street's name, and nothing of walls or ground. What is made up (cars, people) is said with the sources.
7. **Everybody**: all of it works by keyboard (`/` finds, `+` and `-` zoom, Q and E turn, Escape closes) and is named for a screen reader; motion asked to be less is none; on a phone the same things, with larger targets.
8. **The first view** without a place in the address is the old town, near enough for its houses.

Checks: `visitor.test.ts`; `three_checks.mjs` `visitor`.
