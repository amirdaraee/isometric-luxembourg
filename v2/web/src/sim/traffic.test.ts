// The traffic on streets as the v2 graph gives them: cut into short pieces, crossed by rails, drawn closer together
// than their lanes are wide. No vehicle drives into another (the owner, 1 Dec 2026: "I saw cars going into each
// other").
import assert from "node:assert/strict";
import { test } from "node:test";
import { Traffic, joinRoads, type RoadLine } from "./traffic.ts";
import { collisions, type Box } from "../vehicles.ts";

const U = 0.25;
/** A straight road from (x0, y0) to (x1, y1) metres (y north), in n pieces of equal length, ids from id0. */
function pieces(id0: number, x0: number, y0: number, x1: number, y1: number, n: number, more: Partial<RoadLine> = {}): RoadLine[] {
  const out: RoadLine[] = [];
  for (let i = 0; i < n; i++) {
    const a = i / n, b = (i + 1) / n;
    out.push({ id: id0 + i, k: "secondary", o: false, w: 7, ...more,
      p: [(x0 + (x1 - x0) * a) / U, -(y0 + (y1 - y0) * a) / U, (x0 + (x1 - x0) * b) / U, -(y0 + (y1 - y0) * b) / U] });
  }
  return out;
}
const view = { x0: -200 / U, y0: -800 / U, x1: 1200 / U, y1: 800 / U };
const boxes = (t: Traffic): (Box & { type: string })[] => t.cars().map((c) => ({ id: c.id, x: c.x * U, y: -c.y * U, z: 0,
  h: -c.headingScreenRad, L: c.length * U, W: c.width * U, type: c.type }));
/** Runs the traffic for `sec` seconds; returns the seconds any two vehicles overlapped, summed, and what `each` saw. */
function run(t: Traffic, sec: number, each: (b: (Box & { type: string })[], at: number) => void = () => {}): number {
  let over = 0;
  for (let k = 0; k < sec * 10; k++) {
    t.step(0.1, view, 1);
    if (k % 5) continue;
    const b = boxes(t);
    over += collisions(b).length * 0.5;
    each(b, k / 10);
  }
  return over;
}

test("pieces of one street that meet end to end are one line, and each place keeps its piece", () => {
  const r = pieces(10, 0, 0, 30, 0, 3);
  const [one, ...rest] = joinRoads(r);
  assert.equal(rest.length, 0);
  assert.deepEqual(one.parts, [10, 0, 11, 1, 12, 2]);
  assert.deepEqual(one.p.map((v) => v + 0), [0, 0, 40, 0, 80, 0, 120, 0]);
  // another width, or a third street at the joint: not one line
  assert.equal(joinRoads([r[0], { ...r[1], w: 5 }, r[2]]).length, 3);
  const side = pieces(20, 10, 0, 10, 50, 1);
  assert.equal(joinRoads([...r, ...side]).length, 3, "the joint a side street ends at stays");
});

test("on a street cut into pieces of a metre and a half no car drives into the car ahead", () => {
  // 300 m in 200 pieces, to a crossroads with lights where the cars queue
  const roads = [...pieces(0, 0, 0, 300, 0, 200, { k: "primary" }), ...pieces(1000, 300, 0, 600, 0, 1, { k: "primary" }),
    ...pieces(2000, 300, -300, 300, 0, 1, { k: "primary" }), ...pieces(3000, 300, 0, 300, 300, 1, { k: "primary" })];
  const t = new Traffic(roads, { seed: 5, mpp: U, emergency: false, buses: false });
  assert.ok(t.size.signals >= 1, "the crossroads has lights");
  let stopped = 0;
  const over = run(t, 600, () => { stopped = Math.max(stopped, t.cars().filter((c) => c.braking).length); });
  assert.ok(t.stats.spawned > 20 && stopped >= 3, `cars came (${t.stats.spawned}) and queued (${stopped})`);
  assert.equal(over, 0, "seconds of overlap");
  // every car names the piece it is on
  for (const c of t.cars()) if (c.rid < 1000 && c.rid0 < 0) assert.ok(Math.abs(c.rid * 1.5 + 0.75 - c.x * U) < 1.6, `car at ${c.x * U} m on piece ${c.rid}`);
});

test("cars wait for a tram at a level crossing and do not stand on the rails", () => {
  const roads = [...pieces(0, 0, 0, 400, 0, 1, { o: true, w: 3.5 }), ...pieces(1, 400, 0, 600, 0, 1, { o: true, w: 3.5 }),
    ...pieces(2, 400, -200, 400, 0, 1), ...pieces(3, 400, 0, 400, 200, 1)];
  const t = new Traffic(roads, { seed: 2, mpp: U, emergency: false });
  t.setCrossings([{ x: 200 / U, y: 0, tx: 0, ty: 1 }]);
  const onRails = (b: Box) => Math.abs(b.x - 200) < b.L / 2 + 1.3;
  let crossed = 0, stood = 0, during = 0, waited = 0;
  const over = run(t, 900, (b, at) => {
    const shut = at % 60 >= 30;                       // a tram every minute, the crossing shut for half of it
    t.railClosed[0] = shut ? 1 : 0;
    const n = b.filter(onRails).length;
    if (!shut) crossed += n;
    else if (at % 60 >= 36) during += n;              // six seconds for the car on the rails to drive off
    if (shut && at % 60 >= 40) waited = Math.max(waited, t.cars().filter((c) => c.braking && c.x * U < 198).length);
    stood += t.cars().filter((c) => c.braking && Math.abs(c.x * U - 200) < 2).length;
  });
  assert.ok(crossed > 20, `cars cross when it is open (${crossed})`);
  assert.equal(during, 0, "cars on the rails while a tram is there");
  assert.ok(waited >= 2, `cars wait before the rails (${waited})`);
  assert.equal(stood, 0, "cars standing on the rails");
  assert.equal(over, 0, "seconds of overlap");
});

test("lanes keep a vehicle's width from rails beside them and from another street's lanes beside them", () => {
  // two one-way carriageways drawn 3 m apart, and a rail 1.5 m north of the northern one
  const roads = [...pieces(0, 0, 1, 400, 1, 1, { o: true, w: 3.25 }), ...pieces(1, 400, -2, 0, -2, 1, { o: true, w: 3.25 })];
  const rail = [0, -2.5 / U, 400 / U, -2.5 / U];
  const t = new Traffic(roads, { seed: 1, mpp: U, rails: [rail] });
  const lines = t.laneLines({ x0: -10, y0: -100, x1: 2000, y1: 100 });
  assert.equal(lines.length, 2);
  const yAt = (p: number[]) => { let k = 0; for (let i = 0; i < p.length; i += 2) if (Math.abs(p[i] * U - 200) < Math.abs(p[k] * U - 200)) k = i; return -p[k + 1] * U; };
  const [n, s] = lines.map(yAt).sort((a, b) => b - a);
  assert.ok(2.5 - n >= 2.85, `the northern lane is ${(2.5 - n).toFixed(2)} m from the rail`);
  assert.ok(n - s >= 2.85, `the lanes are ${(n - s).toFixed(2)} m apart`);
  // each lane's line is still on its own carriageway (3.25 m wide, about 1 and -2)
  assert.ok(Math.abs(n - 1) <= 1.63 && Math.abs(s + 2) <= 1.63, `the lanes at ${n.toFixed(2)} and ${s.toFixed(2)} are on their streets`);
  // with no room on the street (the carriageways 1 m apart), a lane stays on it and comes as far as its edge
  const tight = new Traffic([...pieces(0, 0, 1, 400, 1, 1, { o: true, w: 3.25 }), ...pieces(1, 400, 0, 0, 0, 1, { o: true, w: 3.25 })], { seed: 1, mpp: U, rails: [rail] });
  const [n2, s2] = tight.laneLines({ x0: -10, y0: -100, x1: 2000, y1: 100 }).map(yAt).sort((a, b) => b - a);
  assert.ok(Math.abs(n2 - 1) <= 1.63 && Math.abs(s2) <= 1.63, `tight: the lanes at ${n2.toFixed(2)} and ${s2.toFixed(2)} are on their streets`);
  // a street on another level (a tunnel under it, 8 m down) is not beside it: neither moves
  const level = (rid: number) => (rid < 100 ? 300 : 292);
  const under = new Traffic([...pieces(0, 0, 0, 400, 0, 1, { o: true, w: 3.25 }), ...pieces(100, 400, -1, 0, -1, 1, { o: true, w: 3.25, t: true })], { seed: 1, mpp: U, level });
  const ys = under.laneLines({ x0: -10, y0: -100, x1: 2000, y1: 100 }).map(yAt).sort((a, b) => b - a);
  assert.ok(Math.abs(ys[0]) < 0.01 && Math.abs(ys[1] + 1) < 0.01, `over and under: the lanes stay at ${ys.map((v) => v.toFixed(2))}`);
});

test("three lanes that come together from two streets go on lane for lane, without a car in another", () => {
  // two lanes and, at 6 degrees to them, one lane, into a street of three
  const roads = [...pieces(0, 0, 0, 300, 0, 1, { k: "primary", o: true, l: 2, w: 6.5 }),
    ...pieces(1, 0, -36, 300, -4.9, 1, { k: "primary", o: true, l: 1, w: 3.25 }),
    ...pieces(2, 300, 0, 300.1, 0, 1, { k: "primary", o: true, l: 2, w: 6.5 }),
    ...pieces(3, 300, -4.9, 300.1, 0, 1, { k: "primary", o: true, l: 1, w: 3.25 }),
    ...pieces(4, 300.1, 0, 700, 0, 1, { k: "primary", o: true, l: 3, w: 9.75 })];
  const t = new Traffic(roads, { seed: 4, mpp: U, emergency: false });
  const over = run(t, 900);
  assert.ok(t.stats.left > 100, `cars drive through (${t.stats.left})`);
  assert.equal(t.stats.deadlocks, 0, "cars removed as stuck");
  assert.equal(over, 0, "seconds of overlap");
});

test("a two-way street too narrow for two cars to pass is driven one way", () => {
  const roads = [...pieces(0, 0, 0, 300, 0, 1, { k: "residential", w: 3.5 }), ...pieces(1, 300, 0, 600, 0, 1, { k: "residential", w: 6 })];
  const t = new Traffic(roads, { seed: 7, mpp: U, emergency: false });
  let wrong = 0, seen = 0;
  const over = run(t, 600, (b) => { for (const c of b) if (c.x < 290) { seen++; if (Math.cos(c.h) < 0) wrong++; } });
  assert.ok(seen > 50, `cars on the narrow street (${seen})`);
  assert.equal(wrong, 0, "cars against the way it is drawn");
  assert.equal(over, 0, "seconds of overlap");
});

test("a one-way street with a bus lane the other way: its lanes share its width evenly, and none makes way into another", () => {
  // three lanes east and a bus lane west on 9.75 m (the Pont Viaduc)
  const t = new Traffic(pieces(0, 0, 0, 400, 0, 1, { o: true, w: 9.75, l: 3, a: 1 | 2 | 8 | 16 }), { seed: 1, mpp: U });
  const yAt = (p: number[]) => { let k = 0; for (let i = 0; i < p.length; i += 2) if (Math.abs(p[i] * U - 200) < Math.abs(p[k] * U - 200)) k = i; return -p[k + 1] * U; };
  const ys = t.laneLines({ x0: -10, y0: -100, x1: 2000, y1: 100 }).map(yAt).sort((a, b) => b - a);
  assert.equal(ys.length, 4);
  for (let i = 0; i < 4; i++) assert.ok(Math.abs(ys[i] - (1.5 - i) * 9.75 / 4) < 0.01, `lane ${i} at ${ys[i].toFixed(2)}`);
  // making way for a siren: a car moves over no further than the lane beside it leaves free; only the lane at the
  // kerb has the kerb's room
  const T = t as any, car = { wid: 1.8 };
  const lanes = (T.lanes as any[]).filter((l) => l.fwd).sort((a, b) => a.idx - b.idx);
  assert.equal(T.room(car, lanes[0], -1), 0, "the first lane: the bus lane is on its left");
  assert.equal(T.room(car, lanes[1], 1), 0, "the middle lane: the third is on its right");
  assert.ok(Math.abs(T.room(car, lanes[2], 1) - (9.75 / 8 - 0.9 - 0.3)) < 0.01, "the third lane: to the kerb");
  // on lanes 3.2 m wide a car in the middle one has what a bus beside it leaves
  const wide = new Traffic(pieces(0, 0, 0, 400, 0, 1, { o: true, w: 9.6, l: 3 }), { seed: 1, mpp: U }) as any;
  const mid = (wide.lanes as any[]).find((l) => l.idx === 1);
  assert.ok(Math.abs(wide.room(car, mid, 1) - (3.2 - 0.9 - 1.275 - 0.3)) < 0.01, `the middle lane of three: ${wide.room(car, mid, 1)}`);
});

test("a bus on a set way takes its turns, draws up at its stop and does not leave before its time", () => {
  // west to a crossroads, where its line turns north; a stop half way to the crossroads
  const roads = [...pieces(0, 0, 0, 300, 0, 1), ...pieces(1, 300, 0, 600, 0, 1), ...pieces(2, 300, 0, 300, 300, 1), ...pieces(3, 300, -300, 300, 0, 1)];
  const t = new Traffic(roads, { seed: 9, mpp: U, emergency: false, buses: false });
  t.step(0.1, view, 0.3);                                          // the streets near the view come alive
  const ok = t.addService({ type: "bus", variant: 1, path: [0, 2], fwd: true, stops: [{ i: 0, x: 150 / U, y: 0, leave: 90 }] });
  assert.ok(ok, "the bus is put on the streets");
  assert.equal(t.services, 1);
  let stoodFrom = -1, stoodTo = -1, north = 0, east = 0, over = 0, seen = 0;
  for (let k = 0; k < 2400 && t.services; k++) {
    t.step(0.1, view, 0.3);
    const all = boxes(t), bus = all.find((b) => b.type === "bus");
    if (k % 5 === 0) over += collisions(all).length * 0.5;
    if (!bus) continue;
    seen++;
    const car = t.cars().find((c) => c.type === "bus")!;
    assert.equal(car.variant, 1, "its livery");
    if (Math.abs(bus.x - 150) < 3 && car.braking && Math.abs(bus.y) < 4) { if (stoodFrom < 0) stoodFrom = t.t; stoodTo = t.t; }
    if (bus.y > 30) north++;
    if (bus.x > 330) east++;
  }
  assert.ok(seen > 300, "the bus drove");
  assert.ok(stoodFrom > 0 && stoodFrom < 60, `it drew up at its stop (at ${stoodFrom.toFixed(0)} s)`);
  assert.ok(stoodTo >= 90 - 0.2, `it stood there until its time (${stoodTo.toFixed(1)} s, due 90)`);
  assert.ok(north > 50 && east === 0, "it turned into its line's street and no other");
  assert.equal(t.services, 0, "at the end of its way it left the streets");
  assert.equal(over, 0, "seconds of overlap");
});

test("a lane that leaves what is drawn is a way out: no car on it turns back", () => {
  // two carriageways cut off at the node they share, 100 m beyond the outline
  const roads = [...pieces(0, 400, 2, 0, 2, 1, { o: true, w: 3.5 }), ...pieces(1, 0, 2, 0, -2, 1, { o: true, w: 3.5 }), ...pieces(2, 0, -2, 400, -2, 1, { o: true, w: 3.5 })];
  const ring: [number, number][] = [[100 / U, -50 / U], [500 / U, -50 / U], [500 / U, 50 / U], [100 / U, 50 / U]];
  for (const [r, turned] of [[undefined, true], [ring, false]] as const) {
    const t = new Traffic(roads, { seed: 3, mpp: U, emergency: false, buses: false, ring: r });
    const came = new Set<number>(), back = new Set<number>();
    run(t, 600, () => { for (const c of t.cars()) { if (c.rid === 0) came.add(c.id); else if (c.rid === 2 && came.has(c.id)) back.add(c.id); } });
    assert.ok(came.size > 20, "cars drive out");
    assert.equal(back.size > 0, turned, r ? "none comes back" : "without an outline they turn back (v1)");
  }
});

test("with mapped lights, lights are there only, and no car passes its line at red", () => {
  const roads = [...pieces(0, 0, 0, 300, 0, 1, { k: "primary" }), ...pieces(1, 300, 0, 600, 0, 1, { k: "primary" }), ...pieces(2, 300, -300, 300, 0, 1, { k: "primary" }), ...pieces(3, 300, 0, 300, 300, 1, { k: "primary" })];
  assert.equal(new Traffic(roads, { seed: 5, mpp: U, emergency: false, buses: false, lights: [] }).size.signals, 0, "none mapped, none there");
  // the line of those who drive east is 18 m before the middle of the crossroads, those driving north have theirs at 15 m
  const t = new Traffic(roads, { seed: 5, mpp: U, emergency: false, buses: false, lights: [{ x: 282, y: 1.6, tx: 1, ty: 0 }, { x: 301.6, y: 15, tx: 0, ty: -1 }, { x: 100, y: 200, tx: 1, ty: 0 }] });
  assert.equal(t.size.signals, 1);
  const seen = new Set<number>(), was = new Map<number, number>();
  let passed = 0, red = 0, waits = 0;
  const over = run(t, 900, (b) => {
    const s = t.lightOf(0); seen.add(s); assert.equal(t.lightOf(2), 0, "a light of no junction stays green");
    if (s === 0) assert.notEqual(t.lightOf(1), 0, "never both green");
    for (const c of b) if (Math.abs(c.h) < 0.2 && c.x < 300 && c.y < 0) {
      const nose = c.x + c.L / 2, before = was.get(c.id);
      if (before !== undefined && before < 282.5 && nose >= 282.5) { passed++; if (s === 2) red++; }
      if (s === 2 && nose > 278 && nose < 282.6) waits++;
      was.set(c.id, nose);
    }
  });
  assert.deepEqual([...seen].sort(), [0, 1, 2]);
  assert.ok(passed > 10 && waits > 10, `cars passed (${passed}) and waited (${waits})`);
  assert.equal(red, 0, "passed at red"); assert.equal(over, 0, "seconds of overlap");
});

test("lanes moved apart once and kept are where the sum puts them; kept for other streets, they are worked out again", () => {
  // two streets 4 m apart, each of two lanes: their lanes lie over one another
  const roads = [...pieces(0, 0, 0, 200, 0, 4), ...pieces(10, 0, 4, 200, 4, 4)], opts = { mpp: U, seed: 1 };
  const own = new Traffic(roads, opts), kept = own.spreadFound!;
  const at = (t: Traffic) => t.laneLines({ x0: -1e5, y0: -1e5, x1: 1e5, y1: 1e5 });
  assert.ok(kept.over.length > 0);
  const again = new Traffic(roads, { ...opts, spread: JSON.parse(JSON.stringify(kept)) });
  assert.deepEqual(at(again), at(own));
  const other = [...roads, ...pieces(20, 0, 60, 300, 60, 3)], asked = new Traffic(other, { ...opts, spread: kept });
  assert.notEqual(asked.spreadFound, kept);
  assert.deepEqual(at(asked), at(new Traffic(other, opts)));
});
