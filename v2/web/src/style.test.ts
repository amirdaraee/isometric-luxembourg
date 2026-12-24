// The art style (gl/style.ts): the poster by day, the blue hour at night, one passing into the other without a step;
// and its shaders are made from the plain light pass, so a change there that breaks them is found here.
import assert from "node:assert/strict";
import { test } from "node:test";
import { INKS, posterShare, STYLE_LIGHT_CUT_FS, STYLE_LIGHT_FS, wallFamily, WALLS, WINMASK_VS } from "./gl/style.ts";
import { LIGHT_FS } from "./gl/shaders.ts";

test("the poster by day, the blue hour once the sun is down", () => {
  for (const el of [10, 17, 45, 64]) assert.equal(posterShare(el), 1);
  for (const el of [0, -3, -20]) assert.equal(posterShare(el), 0);
});

test("dusk passes from one to the other without a step", () => {
  let last = posterShare(-2);
  for (let el = -2; el <= 12; el += 0.1) {
    const p = posterShare(el);
    assert.ok(p >= last - 1e-9 && p - last < 0.03, `at ${el}`);
    last = p;
  }
});

test("each row of inks goes from dark to light", () => {
  const lum = (c: readonly number[]) => 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2];
  for (const name of ["wall", "roof", "roofWarm", "tree", "autumn", "ground", "rock", "green", "water", "snow"] as const) {
    const row = INKS[name] as readonly (readonly number[])[];
    for (let i = 1; i < row.length; i++) assert.ok(lum(row[i]) > lum(row[i - 1]), `${name} ${i}`);
  }
});

test("the style is painted in the light pass and its cutaway form, and leaves the plain pass alone", () => {
  for (const src of [STYLE_LIGHT_FS, STYLE_LIGHT_CUT_FS]) assert.ok(src.includes("uPoster") && src.includes("uWinMask"));
  assert.ok(!LIGHT_FS.includes("uPoster"));
  assert.ok(WINMASK_VS.includes("vMask = ") && !WINMASK_VS.includes("if (r > share"));
});

test("a wall's inks follow its real colour, lighter in the sun than out of it", () => {
  const of = (r: number, g: number, b: number) => wallFamily(r / 255, g / 255, b / 255);
  assert.equal(of(236, 234, 230), "white");      // the Hôtel de Ville's render
  assert.equal(of(238, 226, 200), "cream");
  assert.equal(of(206, 184, 150), "sand");       // Luxembourg sandstone
  assert.equal(of(234, 182, 92), "ochre");
  assert.equal(of(170, 82, 60), "brick");
  assert.equal(of(194, 192, 186), "grey");
  assert.equal(of(84, 84, 98), "dark");
  assert.equal(of(180, 194, 212), "blue");
  const lum = (c: readonly number[]) => 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2];
  for (const [sun, shade] of Object.values(WALLS)) assert.ok(lum(sun) - lum(shade) > 40);
});
