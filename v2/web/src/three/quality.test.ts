import assert from "node:assert/strict";
import { test } from "node:test";
import { SHARP, Sharpness } from "./quality.ts";

/** A device: its pictures take `fixed` ms, and `k` ms for each sharpness squared. */
const run = (s: Sharpness, fixed: number, k: number, n = 600) => { const got: number[] = []; for (let i = 0; i < n; i++) { const v = s.feed(fixed + k * s.now ** 2); if (v !== null) got.push(v); } return got; };

test("a quick device stays sharp", () => assert.deepEqual(run(new Sharpness(2), 4, 2), []));
test("a device slow by its pixels goes down until it keeps up", () => {
  const s = new Sharpness(2);
  run(s, 5, 15);
  assert.ok(5 + 15 * s.now ** 2 <= SHARP.slow && s.now >= 1, String(s.now));
});
test("a device slow by something else gets its sharpness back, for good", () => {
  const s = new Sharpness(2);
  assert.deepEqual(run(s, 60, 0.5), [1.6, 2]);
  assert.deepEqual(run(s, 60, 15), []);
});
test("never under one, nor under a plain screen's own", () => {
  const s = new Sharpness(2); run(s, 0, 100); assert.equal(s.now, 1);
  const p = new Sharpness(1); assert.deepEqual(run(p, 0, 100), []);
});
test("a rest between two drags is not a slow picture", () => {
  const s = new Sharpness(2);
  for (let i = 0; i < 300; i++) assert.equal(s.feed(i % 20 ? 10 : 900), null);
});
