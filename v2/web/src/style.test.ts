// The art style (gl/style.ts): the comic by day, the blue hour at night, one passing into the other without a step;
// and its shaders are made from the plain light pass, so a change there that breaks them is found here.
import assert from "node:assert/strict";
import { test } from "node:test";
import { INKS, dayShare, STYLE_LIGHT_CUT_FS, STYLE_LIGHT_FS, WINMASK_VS } from "./gl/style.ts";
import { LIGHT_FS } from "./gl/shaders.ts";

test("the comic by day, the blue hour once the sun is down", () => {
  for (const el of [10, 17, 45, 64]) assert.equal(dayShare(el), 1);
  for (const el of [0, -3, -20]) assert.equal(dayShare(el), 0);
});

test("dusk passes from one to the other without a step", () => {
  let last = dayShare(-2);
  for (let el = -2; el <= 12; el += 0.1) {
    const p = dayShare(el);
    assert.ok(p >= last - 1e-9 && p - last < 0.03, `at ${el}`);
    last = p;
  }
});

test("the sun is warm, the shade blue and darker", () => {
  const [sr, , sb] = INKS.sun, [hr, hg, hb] = INKS.shade;
  assert.ok(sr > sb && hb > hr);
  assert.ok(sr + INKS.sun[1] + sb > 1.4 * (hr + hg + hb));
});

test("the style is painted in the light pass and its cutaway form, and leaves the plain pass alone", () => {
  for (const src of [STYLE_LIGHT_FS, STYLE_LIGHT_CUT_FS]) assert.ok(src.includes("uDay") && src.includes("uWinMask"));
  assert.ok(!LIGHT_FS.includes("uDay"));
  assert.ok(WINMASK_VS.includes("vMask = ") && !WINMASK_VS.includes("if (r > share"));
});
