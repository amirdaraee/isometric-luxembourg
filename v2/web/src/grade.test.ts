// The hour's light (gl/grade.ts) from v2/config/light.json: day is untouched, golden hour is brighter and warmer
// than day's shade, night is a deep blue and not black, and nothing jumps on the way down.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import type { LightConfig } from "./data.ts";
import { grade, nightFactor } from "./gl/grade.ts";

const cfg = JSON.parse(readFileSync(new URL("../../config/light.json", import.meta.url), "utf8")) as LightConfig;
const lum = (c: number[]) => 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
const DAY = cfg.grade.golden_deg[1];          // the sun's height from which the light's colours are day's
const HIGH = cfg.grade.low_deg![1];           // and from which a shadow is noon's

test("with the sun high, day is one constant: the sun's own tint, white sky, no fill, no moon, hard shadows", () => {
  for (const el of [HIGH, HIGH + 4, 45, 63]) {
    assert.deepEqual(grade(cfg, el), { ...grade(cfg, HIGH), sun: cfg.grade.day_tint });
    const g = grade(cfg, el);
    assert.deepEqual(g.amb, [1, 1, 1]);
    assert.equal(g.fill + g.soft + g.moon + g.desat, 0);
  }
});

test("a low sun's long shadows are not noon's: at winter's midday the sky gives more, light comes back, shadows fade", () => {
  const G = cfg.grade, share = G.low_share!;
  assert.ok(HIGH >= 25 && G.low_deg![0] === DAY, "from 25 degrees or more down to where the golden hour begins");
  const w = grade(cfg, 17);                    // 21 December, 12:30
  assert.ok(lum(w.amb) > 1.15 && w.fill > 0.08 && w.soft > 0.25, `amb ${lum(w.amb).toFixed(2)}, fill ${w.fill.toFixed(2)}, soft ${w.soft.toFixed(2)}`);
  assert.deepEqual(w.sun, G.day_tint, "the sun's colour is day's");
  assert.ok(Math.abs(w.amb[0] - w.amb[1]) < 1e-12 && Math.abs(w.amb[1] - w.amb[2]) < 1e-12, "and the sky's is white");
  // it grows as the sun sinks, and where the golden hour begins it is low_share of the golden hour's full measure
  for (let el = HIGH; el > DAY; el -= 0.5) assert.ok(grade(cfg, el - 0.5).soft >= grade(cfg, el).soft);
  const d = grade(cfg, DAY);
  assert.ok(Math.abs(d.soft - share * G.golden_shadow_soft) < 1e-9 && Math.abs(d.fill - share * G.golden_fill) < 1e-9);
  // from where the golden hour's own is more, the golden hour is as it was (the hour approved on 26 Nov 2026)
  const own = (el: number) => (DAY - el) / (DAY - G.golden_full_deg);
  for (const el of [9.5, 8, 6, 3, 0.5]) {
    assert.ok(own(el) >= share);
    const g = grade(cfg, el), k = Math.min(1, own(el));
    assert.ok(Math.abs(g.soft - G.golden_shadow_soft * k) < 1e-9 && Math.abs(g.fill - G.golden_fill * k) < 1e-9);
    assert.ok(Math.abs(g.amb[0] - (1 + (G.golden_amb_tint[0] - 1) * k) * (1 + (G.golden_amb_gain - 1) * k)) < 1e-9);
  }
});

test("the golden hour begins well before the sun is low: at 10 degrees the sky light is lifted and the shadows are soft", () => {
  const g = grade(cfg, 10), d = grade(cfg, HIGH);
  assert.ok(DAY >= 12, "it begins at 12 degrees or more (the owner, 26 Nov 2026: the evening before it was too dark)");
  assert.ok(lum(g.amb) > 1.15 * lum(d.amb) && g.soft > 0.3 && g.fill > 0.1, `amb ${lum(g.amb).toFixed(2)}, soft ${g.soft.toFixed(2)}`);
});

test("golden hour is brighter and warmer than day's sky light, with soft shadows", () => {
  const g = grade(cfg, 3);
  assert.ok(lum(g.amb) > 1.25, "the sky light is lifted");
  assert.ok(g.amb[0] > g.amb[1] && g.amb[1] > g.amb[2] && g.sun[0] > g.sun[1] && g.sun[1] > g.sun[2], "warm");
  assert.ok(g.sun[2] / g.sun[0] < 0.55, "the sun is orange");
  assert.ok(g.fill > 0.2 && g.soft > 0.5 && g.moon === 0);
});

test("night is a deep blue, not black, and the moon gives the shapes", () => {
  const g = grade(cfg, -20);
  const a = g.amb.map((v) => v * cfg.sun.ambient);
  assert.ok(a[2] > 1.8 * a[0] && a[2] > a[1], "blue");
  // the owner, 4 Dec 2026, chose v1's deeper, warmer night (light.json night.lights.cozy_about): darker and less moon
  assert.ok(lum(a) > 0.1 && lum(a) < 0.45, `the night's own light is ${lum(a).toFixed(2)} of day's ambient scale`);
  assert.ok(g.moon >= 0.15 && g.moonDir[2] > 0.4 && Math.abs(Math.hypot(...g.moonDir) - 1) < 1e-9);
  assert.equal(g.fill, 0);
  assert.equal(nightFactor(cfg, 1), 0);
  assert.equal(nightFactor(cfg, -6), 1);
});

test("a cutaway's opening gets the sky's light only: day as bright as lit stone, warm at golden hour, blue at night", () => {
  const K = cfg.cutaway!, a = cfg.sun.ambient;
  const open = (el: number) => grade(cfg, el).open.map((v) => v * a);
  for (const el of [HIGH, 40, 63]) assert.deepEqual(grade(cfg, el).open, [K.sky_day, K.sky_day, K.sky_day]);
  // by day about the level of the kept outside stone (0.85), well over the shade the opening stood in before (0.48)
  assert.ok(Math.abs(lum(open(40)) - 0.85) < 0.01, `day ${lum(open(40)).toFixed(3)}`);
  const g = open(2), n = open(-20);
  assert.ok(g[0] > g[1] && g[1] > g[2] && Math.abs(lum(g) - 0.84) < 0.02, `golden hour, warm: ${g.map((v) => v.toFixed(2))}`);
  assert.ok(n[2] > 1.8 * n[0] && n[2] > n[1] && Math.abs(lum(n) - 0.155) < 0.02, `night, blue (the sky's light, as the stone round it has it since the deeper night of 4 Dec): ${n.map((v) => v.toFixed(2))}`);
  // it is the hour's sky colour at one level: no channel of it is set apart
  for (const el of [40, 17, 5, 2, -2, -4, -20]) {
    const G = grade(cfg, el), r = G.open.map((v, i) => v / G.amb[i]);
    assert.ok(Math.abs(r[0] - r[1]) < 1e-9 && Math.abs(r[1] - r[2]) < 1e-9);
  }
});

test("nothing jumps between day, golden hour, the blue hour and night", () => {
  const key = (el: number) => { const g = grade(cfg, el); return [...g.sun, ...g.amb, g.fill, g.soft, g.moon, g.desat, ...g.open]; };
  for (let el = HIGH + 2; el > -9; el -= 0.01) {
    const a = key(el), b = key(el - 0.01);
    a.forEach((v, i) => assert.ok(Math.abs(v - b[i]) < 0.012, `value ${i} jumps by ${Math.abs(v - b[i]).toFixed(3)} at ${el.toFixed(2)} deg`));
  }
});
