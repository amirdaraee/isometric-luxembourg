// The sums a large area is found by (three/camera.ts groundBox, squaresIn): node --experimental-strip-types --test
import assert from "node:assert/strict";
import { test } from "node:test";
import { project, setTilt } from "../heading.ts";
import { boxOnMap, groundBox, squaresIn } from "./camera.ts";

const frame = { sx0: -1000, sy1: 5000 }, mpp = 0.125;

test("what is in view stands in the view's box on the ground, at any heading and tilt", () => {
  for (const tilt of [15, 30, 62, 89]) for (const h of [0, 0.3, 1, 2.7]) {
    setTilt(tilt);
    const [cx, cy] = project(4000, 3000, 280, h, frame, mpp), b = groundBox(cx, cy, 1600, 1000, 220, 400, h, frame, mpp);
    let seen = 0;
    for (let e = 2000; e <= 6000; e += 40) for (let n = 1000; n <= 5000; n += 40) for (const z of [220, 300, 400]) {
      const [x, y] = project(e, n, z, h, frame, mpp);
      if (Math.abs(x - cx) > 800 || Math.abs(y - cy) > 500) continue;
      seen++;
      assert.ok(e >= b[0] - 1e-6 && e <= b[2] + 1e-6 && n >= b[1] - 1e-6 && n <= b[3] + 1e-6, `${tilt} ${h}: ${e} ${n} ${z} in ${b}`);
    }
    assert.ok(seen > 10);
    assert.ok(boxOnMap([b[0], b[1], 220], [b[2], b[3], 400], h, frame, mpp)[0] <= cx - 800 + 1e-6);
  }
  setTilt(30);
});

test("the squares a box touches", () => {
  assert.deepEqual(squaresIn([-10, 0, 260, 255], 256, ["-1_0", "0_0", "1_0", "2_0", "0_1", "-1_-1"]), ["-1_0", "0_0", "1_0"]);
});
