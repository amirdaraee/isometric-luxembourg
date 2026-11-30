import test from "node:test";
import assert from "node:assert/strict";
import { day } from "./calendar.ts";
import { eventsOn, instances, type EventInfo } from "./events.ts";
import type { ModelInfo } from "./vehicles.ts";

const ev = (id: string, rule: string, objects: number[][]): EventInfo =>
  ({ id, name: id, rule, season: null, hour: null, note: "", places: [], objects });
const models: ModelInfo[] = [
  { kind: "chalet", first: 0, count: 6, size: [1, 1, 1], colours: [] },
  { kind: "fair_stall", first: 6, count: 6, size: [1, 1, 1], colours: [[255, 0, 0], [0, 0, 255]] },
];

test("an event is on by its rule on the day, or alone when picked", () => {
  const all = [ev("winterlights", "winterlights", []), ev("octave", "octave", [])];
  assert.deepEqual(eventsOn(all, day(2026, 11, 30), null).map((e) => e.id), ["winterlights"]);
  assert.deepEqual(eventsOn(all, day(2026, 8, 12), null), []);
  assert.deepEqual(eventsOn(all, day(2026, 11, 30), "octave").map((e) => e.id), ["octave"]);
});

test("the objects come out in runs of one model, in the area's local metres, with their colours", () => {
  const on = [ev("a", "octave", [[1, 1010, 2020, 300, 0.5, 1, 1], [0, 1001, 2002, 301, 0, -1, 1]]), ev("b", "octave", [[1, 1020, 2030, 302, 0, 0, 2]])];
  const { inst, runs, key } = instances(on, models, [1000, 2000]);
  assert.deepEqual(runs, [[0, 0, 1], [1, 1, 2]]);
  assert.deepEqual([...inst.slice(0, 8)], [1, 2, 301, 0, 1, 1, 1, 1]);
  assert.deepEqual([...inst.slice(8, 16)], [10, 20, 300, 0.5, 0, 0, 1, 1]);          // its second colour
  assert.deepEqual([...inst.slice(16, 24)], [20, 30, 302, 0, 1, 0, 0, 2]);           // its first, twice the size
  assert.equal(key, "a,b");
  assert.deepEqual(instances([ev("c", "octave", [[7, 0, 0, 0, 0, -1, 1]])], models, [0, 0]).runs, []);   // no such model
});
