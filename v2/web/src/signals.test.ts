import { strict as assert } from "node:assert";
import { test } from "node:test";
import { joined, Signals } from "./signals.ts";

test("the masts in view show what the traffic obeys", () => {
  const kinds = ["car", "signal_red", "signal_amber", "signal_green"].map((kind) => ({ kind })) as never;
  const s = new Signals([[1100, 2050, 1, 0, 1101, 2046, 300], [1900, 2050, 0, 1, 1904, 2050, 301]], kinds, [1000, 2000]);
  assert.deepEqual(s.forTraffic()[0], { x: 100, y: -50, tx: 1, ty: -0 });
  s.update({ x0: 0, y0: -100, x1: 200, y1: 0 }, () => 2);
  assert.equal(s.count, 1); assert.equal(s.model[0], 1); assert.deepEqual([...s.inst.slice(0, 4)], [101, 46, 300, 0]);
  s.update({ x0: 0, y0: -100, x1: 2000, y1: 0 }, (i) => i);
  assert.deepEqual([...s.model.slice(0, 2)], [3, 2]);
  const all = joined(s, { count: 1, inst: new Float32Array([1, 2, 3, 4]), size: new Float32Array(4) })!;
  assert.equal(all.count, 3); assert.deepEqual([...all.inst.slice(8)], [1, 2, 3, 4]);
  s.update({ x0: 0, y0: 1, x1: 1, y1: 2 }, () => 0); assert.equal(joined(s, null), null);
});
