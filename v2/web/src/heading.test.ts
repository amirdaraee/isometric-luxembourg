import test from "node:test";
import assert from "node:assert/strict";
import { fromUF, nextHeading, project, toUF, turnIn, turnOut, unproject, viewEN } from "./heading.ts";

const R = Math.SQRT1_2;

test("the heading's screen frame is camera.py's to_uf, exactly", () => {
  // v2/config/camera.py to_uf, heading by heading
  const py = (e: number, n: number, h: number): [number, number] =>
    [[(e + n) * R, (n - e) * R], [(n - e) * R, -(e + n) * R], [-(e + n) * R, (e - n) * R], [(e - n) * R, (e + n) * R]][h] as [number, number];
  for (const [e, n] of [[0, 0], [123.25, -4567.5], [-0.125, 9.75], [3e4, 2e4]])
    for (const h of [0, 1, 2, 3]) {
      const z = (v: number[]) => v.map((x) => x + 0);           // -0 and 0 are one number here
      assert.deepEqual(z(toUF(e, n, h)), z(py(e, n, h)));
      const [u, f] = toUF(e, n, h), [e2, n2] = fromUF(u, f, h);
      assert.ok(Math.abs(e2 - e) < 1e-9 && Math.abs(n2 - n) < 1e-9);
    }
  assert.deepEqual(turnOut(...turnIn(3, -7, 3), 3).map((x) => x + 0), [3, -7]);
});

test("a turn's way: heading 1 turns the map clockwise on the screen, the camera looking south-west", () => {
  // east is down and to the right at heading 0, down and to the left at heading 1 (sy grows up the screen)
  const [u0, f0] = toUF(1, 0, 0), [u1, f1] = toUF(1, 0, 1);
  assert.ok(u0 > 0 && f0 < 0 && u1 < 0 && f1 < 0);
  const [ve, vn] = viewEN(1);
  assert.ok(ve < 0 && vn < 0);
  assert.deepEqual(viewEN(0), [-R * Math.sqrt(3) / 2, R * Math.sqrt(3) / 2]);
});

test("a point projected and back, for every heading", () => {
  const frame = { sx0: -5120, sy1: 2048 }, mpp = 0.125;
  for (const h of [0, 1, 2, 3]) {
    const [mx, my, d] = project(812.5, -1302.25, 288.5, h, frame, mpp);
    const [e, n, z] = unproject(mx, my, d, h, frame, mpp);
    assert.ok(Math.abs(e - 812.5) < 1e-6 && Math.abs(n + 1302.25) < 1e-6 && Math.abs(z - 288.5) < 1e-6, `heading ${h}`);
  }
});

test("the next heading passes over those the release does not have", () => {
  assert.equal(nextHeading(0, 1, [0, 1, 2, 3]), 1);
  assert.equal(nextHeading(0, -1, [0, 1, 2, 3]), 3);
  assert.equal(nextHeading(0, -1, [0, 1]), 1);
  assert.equal(nextHeading(1, 1, [0, 1]), 0);
  assert.equal(nextHeading(0, 1, [0]), 0);
});
