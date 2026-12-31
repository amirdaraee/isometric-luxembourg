import assert from "node:assert/strict";
import { test } from "node:test";
import { PACE, Pace, paceAt } from "./pace.ts";

const run = (p: Pace, from: number, to: number, step = 1000 / 120) => { let n = 0; for (let t = from; t < to; t += step) if (p.due(t) !== null) n++; return n; };

test("thirty a second in use, fifteen when watched, none when left alone", () => {
  const p = new Pace(0);
  assert.ok(Math.abs(run(p, 0, 10000) - 300) <= 10);
  assert.ok(Math.abs(run(p, 25000, 35000) - 150) <= 5);
  assert.equal(run(p, PACE.restAfter + 100, PACE.restAfter + 60000), 0);
  assert.equal(paceAt(PACE.restAfter), Infinity);
});

test("a touch wakes it, and the clock goes on where it stood", () => {
  const p = new Pace(0);
  run(p, 0, 59990);
  const before = p.clock(59990);
  run(p, 60000, 600000);
  p.touch(600000);
  assert.equal(p.due(600000), 0.1);
  assert.ok(Math.abs(p.clock(600000) - before) < 100);
  assert.ok(run(p, 600010, 601010) >= 28);
});
