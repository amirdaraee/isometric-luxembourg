import assert from "node:assert/strict";
import { test } from "node:test";
import { FLOCKS, PER_FLOCK, birdShare, birdsAt, makeFlocks } from "./birds.ts";

test("birds: a few flocks, spread over the places, the same each time; none at night", () => {
  const places: [number, number, number][] = [[0, 0, 250], [10, 10, 250], [2000, 0, 300], [0, 2000, 280], [2000, 2000, 260]];
  const a = makeFlocks(places), b = makeFlocks(places);
  assert.equal(a.length, FLOCKS);
  assert.deepEqual(a, b);
  for (const f of a) {
    assert.ok(f.birds.length >= PER_FLOCK[0] && f.birds.length <= PER_FLOCK[1]);
    assert.ok(f.c[2] > 250 + 30);                                // above the ground they circle over
  }
  const spread = Math.min(...a.slice(1).map((f) => Math.hypot(f.c[0] - a[0].c[0], f.c[1] - a[0].c[1])));
  assert.ok(spread > 500, `flocks spread, nearest ${spread.toFixed(0)} m`);
  assert.equal(birdShare(-10), 0);
  assert.equal(birdShare(30), 1);
  const at = birdsAt(a[0], 12.3);
  assert.equal(at.length, a[0].birds.length);
  for (const x of at) assert.ok(x.wing >= -1 && x.wing <= 1);
});
