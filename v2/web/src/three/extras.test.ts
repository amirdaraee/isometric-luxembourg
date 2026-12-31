import assert from "node:assert/strict";
import { test } from "node:test";
import { placesOpen, withExtras, type Extras } from "./extras.ts";
import type { BlockInfo, WorldInfo } from "./world.ts";

const block = (f: string, n = 9): BlockInfo => ({ f, o: [0, 0], lo: [0, 0, 0], hi: [1, 1, 1], n, runs: [[0, n]], sheets: [[8, 8]], t: 0 });
test("extras put new vertices in a block's place, keep its pictures, and add their own", () => {
  const w = { blocks: [block("b_1"), block("b_2")], trees: { summer: [], bare: [] }, far: { scale: 0.13, blocks: [block("far_1")], trees: { summer: [], bare: [] } } } as unknown as WorldInfo;
  const x: Extras = { world: "w", add: [block("x_1")], far: [block("x_far")], replace: { b_2: { n: 3, runs: [[0, 3]] } }, shares: { far_1: [[0, 9]] } };
  const r = withExtras(w, x);
  assert.deepEqual(r.blocks.map((b) => [b.f, b.n, b.v]), [["b_1", 9, undefined], ["b_2", 3, "x/"], ["x_1", 9, "x/"]]);
  assert.deepEqual(r.blocks[1].sheets, [[8, 8]]);
  assert.deepEqual(r.far!.blocks.map((b) => b.f), ["far_1"]);
  assert.deepEqual(r.far!.more!.map((b) => b.f), ["x_far"]);
  assert.equal(w.blocks.length, 2);
});

test("people sit outside by day and in the evening, not at night, in rain or on snow", () => {
  assert.deepEqual([3, 7.9, 8, 13, 22.9, 23].map((hour) => placesOpen({ hour })), [false, false, true, true, true, false]);
  assert.equal(placesOpen({ hour: 13, snow: true }), false);
  assert.equal(placesOpen({ hour: 13, weather: { rain: 0.4, snowfall: 0 } }), false);
});
