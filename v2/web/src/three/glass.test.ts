import assert from "node:assert/strict";
import { test } from "node:test";
import { GLASS_W, glassTable } from "./glass.ts";

test("a building of glass is found by its number, and no other is one", () => {
  const { data, h } = glassTable([[3, 110, 220, 300, 3.5, 0, 65535], [200, 111, 221, 301, 3.6, 4, 1]], [100, 200]);
  assert.equal(data.length, GLASS_W * h * 4);
  assert.equal(h, 2);
  const at = (i: number) => [...data.slice(i * 8, i * 8 + 6)].map((v) => Math.round(v * 100) / 100);
  assert.deepEqual(at(3), [10, 20, 300, 3.5, 1, 65535]);
  assert.deepEqual(at(200), [11, 21, 301, 3.6, 5, 1]);
  assert.equal(at(4)[4], 0);
});
