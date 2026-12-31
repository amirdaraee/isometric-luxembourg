import assert from "node:assert/strict";
import { test } from "node:test";
import { tris, tufts } from "./unblock.ts";

/** Triangles of these sizes; every vertex has its triangle's number as its colour. */
const block = (sizes: number[]) => {
  const b = new ArrayBuffer(sizes.length * 3 * 44), f = new Float32Array(b), u = new Uint8Array(b);
  sizes.forEach((s, t) => { for (let k = 0; k < 3; k++) { const i = t * 3 + k; f[i * 11] = k === 1 ? s : 0; f[i * 11 + 1] = k === 2 ? s : 0; f[i * 11 + 6] = k; u[i * 44 + 20] = t; } });
  return b;
};
test("a block's vertices keep their order", () => {
  const t = tris(block([1, 3, 2]), false);
  assert.deepEqual([...t.col].filter((_, i) => i % 4 === 0), [0, 0, 0, 1, 1, 1, 2, 2, 2]);
  assert.equal(t.areas, undefined);
});
test("a leafless tree's largest triangles come first, each whole", () => {
  const t = tris(block([1, 3, 2]), true);
  assert.deepEqual([...t.col].filter((_, i) => i % 4 === 0), [1, 1, 1, 2, 2, 2, 0, 0, 0]);
  assert.deepEqual([...t.areas!], [4.5, 2, 0.5]);
  assert.deepEqual([...t.uv].filter((_, i) => i % 2 === 0), [0, 1, 2, 0, 1, 2, 0, 1, 2]);
  assert.deepEqual([...t.pos.subarray(0, 9)], [0, 0, 0, 3, 0, 0, 0, 3, 0]);
});
test("all tufts are kept, the crowns' insides first", () => {
  const b = new ArrayBuffer(6 * 32), u = new Uint8Array(b), h = new Uint16Array(b);
  for (let i = 0; i < 6; i++) { u[i * 32 + 23] = i % 2 ? 2 : 1; h[i * 16 + 14] = i; }
  const t = tufts(b);
  assert.equal(t.first, 3);
  assert.deepEqual([...t.id].filter((_, i) => i % 2 === 0).sort(), [0, 1, 2, 3, 4, 5]);
  assert.deepEqual([...t.id].filter((_, i) => i % 2 === 0).slice(0, 3), [0, 2, 4]);
});
