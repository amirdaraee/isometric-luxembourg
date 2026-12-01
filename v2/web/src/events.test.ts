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

test("an event's points of light: lights in trees stay, torches walk their way, a firework goes up and bursts", async () => {
  const { eventSparks, eventsMove, SPARK_FLOATS } = await import("./events.ts");
  const base = { name: "", rule: "", season: null, hour: null, note: "", places: [], objects: [] };
  const route = Array.from({ length: 201 }, (_, i) => [1000 + i * 2, 500, 300]);            // 400 m eastwards
  const ev = [
    { ...base, id: "a", sparks: { at: [[10, 20, 305], [12, 21, 306]], rgb: [255, 200, 100] } },
    { ...base, id: "b", torches: { route, rgb: [255, 150, 60], from_hour: 21.5, minutes: 75, every_m: 2.5, length_m: 100, speed_m_s: 1 } },
    { ...base, id: "c", fireworks: { e: 0, n: 0, z: 300, rgb: [[255, 0, 0], [0, 255, 0]], from_hour: 23, minutes: 17, burst_m: [100, 180] as [number, number] } },
  ];
  const out = new Float32Array(SPARK_FLOATS * 4096);
  const at = (sec: number) => { const n = eventSparks(ev, sec, [0, 0], out); return Array.from({ length: n }, (_, i) => Array.from(out.subarray(i * 8, i * 8 + 8))); };
  // noon: the lights in the trees only (the compositor shows them from dusk), and nothing moves
  let s = at(12 * 3600);
  assert.equal(s.length, 2);
  assert.deepEqual(s[0].slice(0, 3), [10, 20, 305]);
  assert.equal(eventsMove(ev, 12 * 3600), false);
  // 60 s after the procession sets out: its head is 60 m along, a torch every 2.5 m behind it
  s = at(21.5 * 3600 + 60).slice(2);
  assert.equal(s.length, 25);
  assert.ok(Math.abs(Math.max(...s.map((p) => p[0])) - 1060) < 0.01 && Math.min(...s.map((p) => p[0])) >= 1000);
  assert.ok(s.every((p) => Math.abs(p[1] - 500) <= 1.21 && p[2] === 300), "on their way, a few abreast");
  assert.equal(eventsMove(ev, 21.5 * 3600 + 60), true);
  // 500 s in: its head has left the way's end (400 m), and torches fill the way
  s = at(21.5 * 3600 + 500).slice(2);
  assert.ok(s.length === 161 && Math.max(...s.map((p) => p[0])) <= 1400.01 && Math.min(...s.map((p) => p[0])) >= 1000);
  // the last torch sets out when its 75 minutes are up, and walks the way to its end
  assert.equal(at(21.5 * 3600 + 75 * 60 + 200).slice(2).length, 81);
  assert.equal(at(21.5 * 3600 + 75 * 60 + 401).slice(2).length, 0);
  // the fireworks: a second in, one shell going up; five seconds in, sparks of bursts in the sky, the same each time
  s = at(23 * 3600 + 1).slice(2);
  assert.equal(s.length, 1);
  assert.ok(s[0][2] > 300 && s[0][2] < 480);
  s = at(23 * 3600 + 5).slice(2);
  assert.ok(s.length >= 56 && s.every((p) => p[2] > 300), `${s.length} sparks over the launch place`);
  assert.deepEqual(at(23 * 3600 + 5).slice(2), s);
  assert.equal(at(23 * 3600 + 17 * 60 + 30).slice(2).length, 0, "over");
});
