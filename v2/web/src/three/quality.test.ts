import assert from "node:assert/strict";
import { test } from "node:test";
import { SHARP, Sharpness, stillSharpness } from "./quality.ts";

/** Moves of 60 pictures with rests between; a picture takes `fixed` ms and `k` for each sharpness squared. The last move's sharpness. */
const moves = (s: Sharpness, fixed: number, k: number, n = 20) => { let t = 0, v = s.still; for (let i = 0; i < n; i++) { t += 1000; for (let j = 0; j < 60; j++) { v = s.at(t, true); t += Math.max(8, fixed + k * v * v); } } return v; };

test("a big window on a dense screen has no more pixels than a picture may", () => {
  const v = stillSharpness(2, 2552, 1321);
  assert.ok(v * v * 2552 * 1321 <= SHARP.pixels + 1);
  assert.equal(stillSharpness(2, 390, 844), 2);
  assert.equal(stillSharpness(1, 1400, 900), 1);
});
test("sharp at rest, less while it moves", () => {
  const s = new Sharpness(2);
  assert.equal(s.at(0, false), 2);
  assert.equal(s.at(10, true), 2 * SHARP.first);
  assert.equal(s.at(100, false), 2 * SHARP.first);
  assert.equal(s.at(10 + SHARP.restMs, false), 2);
});
test("a quick device moves as sharp as it rests", () => assert.equal(moves(new Sharpness(2), 2, 1), 2));
test("a slower one finds what it keeps up with, and no less than the least", () => {
  const v = moves(new Sharpness(2), 5, 12);
  assert.ok(5 + 12 * v * v <= SHARP.slow + 1 && v > 2 * SHARP.least, String(v));
  assert.equal(moves(new Sharpness(2), 100, 50), 2 * SHARP.least);
});
test("the sharpness holds through a move, unless the device is far behind", () => {
  const s = new Sharpness(1), seen = new Set<number>();
  for (let t = 0; t < 3000; t += 30) seen.add(s.at(t, true));
  assert.equal(seen.size, 1);
});
