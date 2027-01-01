import { test } from "node:test";
import assert from "node:assert/strict";
import { bales, CROPS, dayOf, grazing, late, LOOK, look, PHASES, table, work } from "./crops.ts";
import { Farm, onWay, upAndDown, type FarmInfo } from "./farm.ts";

test("every crop has a look for every day, and the year closes", () => {
  for (const c of CROPS) {
    const S = LOOK[c];
    assert.equal(S[0][0], 1); assert.equal(S[S.length - 1][0], 366);
    for (let i = 1; i < S.length; i++) assert.ok(S[i][0] > S[i - 1][0], `${c}: day ${S[i][0]} after ${S[i - 1][0]}`);
    const a = look(c, 1), b = look(c, 366);
    assert.ok(Math.abs(a.high - b.high) < 0.06 && a.top.every((v, k) => Math.abs(v - b.top[k]) < 40), c);
  }
});

test("the year as it is farmed here", () => {
  assert.ok(look("rape", dayOf(5, 5)).top[0] > 230 && look("rape", dayOf(5, 5)).top[2] < 60);          // in flower
  assert.ok(look("wheat", dayOf(7, 15)).high > 0.7 && look("wheat", dayOf(8, 1)).high < 0.2);           // cut in the last week of July
  assert.ok(look("maize", dayOf(8, 25)).high > 2.4 && look("maize", dayOf(10, 5)).high < 0.2);
  assert.ok(grazing("pasture", dayOf(7, 1)) && !grazing("pasture", dayOf(1, 15)) && !grazing("wheat", dayOf(7, 1)));
});

test("work is done where the look changes: what is cut was standing, what is ploughed is bare", () => {
  for (const c of CROPS) for (let d = 1; d <= 365; d++) for (const p of [0, 7]) {
    const w = work(c, p, d), t = d - late(p);
    if (w === "combine") assert.ok(look(c, t - 3).high > 0.7 && look(c, t + 3).high < 0.3, `${c} ${d}`);
    if (w === "drill") assert.ok(look(c, t).high < 0.13, `${c} ${d}`);
    if (bales(c, p, d)) assert.ok(look(c, t).high < 0.3, `${c} ${d}: bales in a standing crop`);
  }
});

test("the table holds every crop at every pace", () => {
  const t = table(200);
  assert.equal(t.length, CROPS.length * PHASES * 12);
  assert.ok(t.every((v) => Number.isFinite(v) && v >= 0));
});

const ways = [[0, 50, 0, 2000, 50, 10], [0, 300, 0, 2000, 300, 10], [0, 550, 0, 2000, 550, 10]];
const info: FarmInfo = { crops: [...CROPS], fields: [[1000, 2000, 0, 3, 5, ways], [1000, 2100, 9, 3, 6, ways], [5000, 2000, 0, 3, 7, ways]] };
const models = ["farm_combine", "farm_baler", "farm_bale", "farm_cow", "farm_cow_brown", "farm_plough"].map((kind) => ({ kind, size: [3, 2, 2] })) as never;

test("a machine keeps to its field and never jumps", () => {
  const w = ways.map((p) => Float32Array.from(p, (v) => v / 10)), f = { ways: w, long: [200, 200, 200] };
  let was = upAndDown(f, 0, 2);
  for (let s = 0.5; s < 1400; s += 0.5) {
    const p = upAndDown(f, s, 2);
    assert.ok(p[0] > -6 && p[0] < 206 && p[1] > 0 && p[1] < 60);
    assert.ok(Math.hypot(p[0] - was[0], p[1] - was[1]) < 6, `${s}: ${was} ${p}`);
    was = p;
  }
  assert.deepEqual(onWay(w[0], 100).slice(0, 2).map(Math.round), [100, 5]);
});

test("the right things at the right time, in view only", () => {
  const F = new Farm(info, models, [1000, 2000]), box = { x0: -50, y0: -50, x1: 400, y1: 400 };
  F.update(box, 212.5, 12 * 3600, true);
  assert.ok(F.put.farm_bale > 6, JSON.stringify(F.put));
  F.update(box, 20.5, 12 * 3600, true); assert.equal(F.count, 0);
  F.update({ x0: 9000, y0: 0, x1: 9100, y1: 90 }, 212.5, 12 * 3600, true); assert.equal(F.count, 0);
  let seen = 0;
  for (let d = 196; d < 210; d++) { F.update(box, d + 0.5, 14 * 3600, true); seen += F.put.farm_combine ?? 0; F.update(box, d + 0.5, 3 * 3600, true); assert.equal(F.put.farm_combine ?? 0, 0); }
  assert.ok(seen >= 1);
});
