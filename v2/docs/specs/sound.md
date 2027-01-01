# The city's sound

The three.js viewer's (`v2/web/src/sounds/`). The owner, 31 December 2026: "sound to be reworked, some of the sound effects are too generic"; asked, they chose real recordings, openly licensed, a few MB, loaded only
when the sound is on. Today's flat viewer keeps the sounds it makes itself (`sound.ts`).

1. **Recordings.** `v2/data/sounds.json` names each one: its page on Wikimedia Commons, maker, licence, and which part is used. `python -m v2.data.sounds fetch` gets them, one at a time and with the waits the server asks
   for, into `data/v2/sounds/raw`; `make` cuts them, brings them to one level and writes the files and `list.json` beside the viewer's code. Public domain, CC0, CC BY and CC BY-SA only. All together under 5 MB.
2. **Beds** go on and on: traffic, a river's water (fountains too), rain, wind, people on the squares, crickets. How loud each is follows what the screen shows (`mix()`, `beds()`), the hour and the weather. A bed begins
   somewhere in its midst and its end runs into the next beginning; it is over a minute long, so nothing comes again within one.
3. **Single sounds** come from where they happen: a tram or a train that moves, a plane, the cathedral's bell, each from its side of the screen and as loud as it is near. A tram at its stop is silent. Birds call from
   anywhere: the great tit in the first half of the year, the blackbird in spring's first and last light, the sparrow always, the owl by night. Thunder in a storm. None again within a minute after its end.
4. **The bells** strike the hour from 7 to 22; at noon and at seven in the evening all of them ring after it, as Luxembourg's churches do: the bells of Hostert, by Findel.
5. **Nothing is loaded** before the sound is turned on, and then only what is to be heard.
6. **Said as it is**: no recording but Hostert's was made in Luxembourg. The trams are Lyon's and Melbourne's, the train a Finnish one, the bell a French village's.

Checks: `play.test.ts` (the minute, the birds' times, the size, every file with its maker and licence); `three_checks.mjs` `sound`.
