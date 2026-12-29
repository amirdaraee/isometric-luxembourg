import test, { afterEach } from "node:test";
import assert from "node:assert/strict";
import { project, setTilt, tiltSC, unproject, viewEN } from "../heading.ts";
import { axes, boxOnMap, clampTilt, depthRange, shortWay, wrapHeading, type V3 } from "./camera.ts";

const frame = { sx0: 4741.3037109375, sy1: 5334.111328125 }, mpp = 0.125;
const dot = (a: ArrayLike<number>, b: ArrayLike<number>) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
afterEach(() => setTilt(30));

test("a point projected and back, at any heading and tilt", () => {
  for (const h of [0, 0.37, 1, 2.5, 3.999]) for (const t of [15, 30, 61.5, 89]) {
    setTilt(t);
    const back = unproject(...project(7220.5, 10166.25, 303.5, h, frame, mpp), h, frame, mpp);
    [7220.5, 10166.25, 303.5].forEach((v, i) => assert.ok(Math.abs(back[i] - v) < 1e-6, `${h} ${t}`));
  }
});

test("the first camera's sums are what they were, to the last bit", () => {
  setTilt(45); setTilt(30);
  assert.deepEqual(tiltSC(), [0.5, Math.sqrt(3) / 2]);
  assert.deepEqual(viewEN(0), [-Math.SQRT1_2 * Math.sqrt(3) / 2, Math.SQRT1_2 * Math.sqrt(3) / 2]);
});

test("the axes stand square on each other and agree with project()", () => {
  for (const h of [0, 0.8, 3.1]) for (const t of [20, 30, 75]) {
    setTilt(t);
    const { right, up, fwd } = axes(h), P: V3 = [31, -7, 4], o = project(0, 0, 0, h, frame, mpp), p = project(...P, h, frame, mpp);
    for (const [a, b, v] of [[right, right, 1], [up, up, 1], [fwd, fwd, 1], [right, up, 0], [right, fwd, 0], [up, fwd, 0]] as const) assert.ok(Math.abs(dot(a, b) - v) < 1e-12);
    assert.ok(Math.abs((p[0] - o[0]) * mpp - dot(right, P)) < 1e-9);
    assert.ok(Math.abs((o[1] - p[1]) * mpp - dot(up, P)) < 1e-9);
    assert.ok(Math.abs(p[2] - o[2] - dot(fwd, P)) < 1e-9);
  }
});

test("a box's depths and its place on the map hold every point of it", () => {
  const lo: V3 = [10, 20, 280], hi: V3 = [90, 55, 340];
  for (const h of [0, 1.3, 2.75]) for (const t of [15, 50, 89]) {
    setTilt(t);
    const [a, b] = depthRange(lo, hi, h), box = boxOnMap(lo, hi, h, frame, mpp);
    for (let i = 0; i < 27; i++) {
      const at = [i % 3, Math.floor(i / 3) % 3, Math.floor(i / 9)].map((k, j) => lo[j] + (hi[j] - lo[j]) * k / 2) as V3, [x, y, d] = project(...at, h, frame, mpp);
      assert.ok(d >= a - 1e-9 && d <= b + 1e-9 && x >= box[0] - 1e-6 && x <= box[2] + 1e-6 && y >= box[1] - 1e-6 && y <= box[3] + 1e-6);
    }
  }
});

test("headings wrap, and turn the short way", () => {
  assert.equal(wrapHeading(-0.5), 3.5); assert.equal(wrapHeading(4), 0); assert.equal(wrapHeading(3.9999), 0);
  assert.equal(shortWay(3.5, 0), 0.5); assert.equal(shortWay(0.5, 0), -0.5); assert.equal(shortWay(0, 3), -1);
  assert.deepEqual([clampTilt(3), clampTilt(40), clampTilt(120)], [15, 40, 89]);
});
