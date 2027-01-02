import assert from "node:assert/strict";
import { test } from "node:test";
import { covers, fillOut, pagesTouched, shadowRegion } from "../heightmap.ts";
import { rows, unlean, unstrips } from "./lean.ts";
import type { WorldInfo } from "./world.ts";

test("an index written short comes back whole", () => {
  const q = { name: "summer_", f: ["1_2", "1_3e"], n: [114, 9], t: [1, 0], o: [[72832, -64], [77248, 64]], lo: [[5552, -57], [0, 1], [32376, 2]], hi: [[168, 1], [6225, 1], [258, 1]] };
  const [a, b] = rows(q);
  assert.deepEqual(a, { f: "summer_1_2", o: [72832, 77248], lo: [55.52, 0, 323.76].map(Math.fround), hi: [57.2, 62.25, 326.34].map(Math.fround), n: 114, runs: [[0, 114]], sheets: [], t: 1 });
  assert.deepEqual([b.f, b.o, b.lo[0], b.runs], ["summer_1_3e", [72768, 77312], Math.fround(-0.57), [[0, 9]]]);
  assert.deepEqual(Object.entries(unstrips([[343, -2, "", "203"], [9, 4, "e", "1"]])), [["343_-2", 2], ["343_-1", 0], ["343_0", 3], ["9_4e", 1]]);
  const plain = { blocks: [a], plan: { u0: 1, tiles: { 0: { "1_1": 2 } } } } as unknown as WorldInfo;
  assert.deepEqual(unlean(plain), plain);
});

test("only the pages a box touches are asked for, and none outside the region", () => {
  const r = shadowRegion(36000, 27000, 512, 20000, 15000, 1400);
  assert.deepEqual([r.stride, r.w, r.h], [1, 2048, 2048]);
  const at = (x: number, y: number, w: number) => pagesTouched(r, [r.x + x, r.y + y, r.x + x + w, r.y + y + w]);
  assert.deepEqual(at(600, 600, 300), [512, 512, 1024, 1024]);
  assert.deepEqual(at(510, 600, 600), [0, 512, 1536, 1536]);           // (a cell's neighbours are read too)
  assert.deepEqual(at(-900, 1900, 5000), [0, 1536, 2048, 2048]);
});

test("what is not there yet goes on as its nearest cell", () => {
  const a = new Uint8Array(4 * 3 * 2); a.set([1, 2, 3, 4], (1 * 4 + 1) * 2);
  fillOut(a, 4, 3, 2, [1, 1, 3, 2]);
  const row = [1, 2, 1, 2, 3, 4, 3, 4];
  assert.deepEqual([...a], [...row, ...row, ...row]);
});

test("the pages there are enough when they hold all that is needed of the same region", () => {
  assert.ok(covers("2/0/0", "2/0/0", [0, 0, 512, 512]) && covers("2/0/0 0,0,1024,512", "2/0/0", [512, 0, 1024, 512]));
  assert.ok(!covers("2/0/0 0,0,1024,512", "2/0/0", [512, 0, 1024, 1024]) && !covers("2/0/05", "2/0/0", [0, 0, 1, 1]) && !covers(undefined, "2/0/0", [0, 0, 1, 1]));
});
