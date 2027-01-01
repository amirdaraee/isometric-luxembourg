import { test } from "node:test";
import assert from "node:assert/strict";
import { Parked, taken } from "./parked.ts";

const models = [{ kind: "car" }, { kind: "parked_car", size: [4.4, 1.85, 1.45] }] as never;

function bytes(rows: [e: number, n: number, z: number, way: number, use: number, paint: number, turn: number][]) {
  const d = new DataView(new ArrayBuffer(rows.length * 12));
  rows.forEach(([e, n, z, way, use, paint, turn], i) => {
    d.setUint32(i * 12, e * 10 + turn * 2 ** 24, true); d.setUint32(i * 12 + 4, n * 10, true); d.setUint16(i * 12 + 8, z * 50, true);
    d.setUint8(i * 12 + 10, way); d.setUint8(i * 12 + 11, use * 16 + paint);
  });
  return d.buffer;
}
const info = (n: number) => ({ sets: [{ at: [1000, 2000, 300] as [number, number, number], n, file: "parked.bin" }], paint: [[1, 1, 1], [0.5, 0.25, 0]] as [number, number, number][] });
const all = { x0: -1e6, y0: -1e6, x1: 1e6, y1: 1e6 };

test("offices fill by day and homes by night", () => {
  assert.ok(taken(1, 11, false) > 0.75 && taken(1, 2, false) < 0.15);
  assert.ok(taken(0, 2, false) > 0.7 && taken(0, 11, false) < 0.4);
  assert.ok(taken(1, 11, true) < 0.5);                          // a day of rest
  assert.equal(taken(3, 2, false), taken(3, 14, false));        // the airport
});

test("a car comes back from its twelve bytes", () => {
  const p = new Parked(info(1), [bytes([[20.5, 30.1, 12.5, 64, 3, 1, 200]])], models, [900, 1900]);
  assert.ok(p.near(all, 12, false, true));
  const near = (a: number, b: number) => assert.ok(Math.abs(a - b) < 1e-3, `${a} ${b}`);
  [120.5, 130.1, 312.5, Math.PI / 2, 0.5, 0.25, 0, 1].forEach((v, i) => near(p.inst[i], v));
  assert.equal(p.casts.length, 8); assert.equal(p.model, 1);
});

test("only those round the view, and only when they change", () => {
  const p = new Parked(info(3), [bytes([[10, 10, 0, 0, 3, 0, 0], [500, 10, 0, 0, 3, 0, 0], [12, 10, 0, 0, 3, 0, 255]])], models, [1000, 2000]);
  const box = { x0: 0, y0: 0, x1: 100, y1: 100 };
  assert.ok(p.near(box, 12, false, false)); assert.equal(p.count, 1);      // the third comes last, and the park is not full
  assert.ok(!p.near(box, 12.01, false, false)); assert.equal(p.casts.length, 0);
  assert.ok(p.near(all, 12, false, false)); assert.equal(p.count, 2);
});

test("a file of another length is refused", () => assert.throws(() => new Parked(info(2), [bytes([[1, 1, 0, 0, 0, 0, 0]])], models, [0, 0])));
