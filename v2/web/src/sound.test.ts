import assert from "node:assert/strict";
import { test } from "node:test";
import { mix, strokes, type Scene } from "./sound.ts";

const S = (o: Partial<Scene> = {}): Scene => ({ pxPerM: 4, hour: 12, el: 40, month: 7, wind: 2, rain: 0, traffic: 0.6,
  share: { water: 0, trees: 0.3, streets: 0.2, green: 0.3 }, ...o });

test("the sound follows the map: birds by day, crickets on a summer night, the river where it shows, rain when it rains", () => {
  assert.ok(mix(S()).birds > 0.3);
  assert.equal(mix(S({ el: -20, hour: 23 })).birds, 0);
  assert.ok(mix(S({ el: -20, hour: 23 })).crickets > 0.3);
  assert.equal(mix(S({ el: -20, hour: 23, month: 12 })).crickets, 0);
  assert.equal(mix(S()).water, 0);
  assert.ok(mix(S({ share: { water: 0.3, trees: 0, streets: 0, green: 0 } })).water > 0.5);
  assert.ok(mix(S({ pxPerM: 0.25, share: { water: 0.3, trees: 0, streets: 0, green: 0 } })).water < 0.05);   // not from afar
  assert.ok(mix(S({ rain: 0.8 })).rain > 0.7);
  assert.ok(mix(S({ wind: 10 })).wind > mix(S({ wind: 1 })).wind);
  for (const v of Object.values(mix(S({ wind: 40, rain: 3, traffic: 2 })))) assert.ok(v >= 0 && v <= 1);
});

test("the bells strike the hour, from 7 to 22, on a twelve-hour clock", () => {
  assert.equal(strokes(6.5), 0);
  assert.equal(strokes(7), 7);
  assert.equal(strokes(12), 12);
  assert.equal(strokes(13.2), 1);
  assert.equal(strokes(22), 10);
  assert.equal(strokes(23), 0);
});
