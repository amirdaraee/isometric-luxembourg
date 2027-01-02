// Layer 12 on a small synthetic network: v1's simulation drives on the v2 graph's roads, and every vehicle's height
// is its edge's profile (no jumps); trams follow their matched run and take the track's profile.
import assert from "node:assert/strict";
import { test } from "node:test";
import { declutter, overlaps, type Label } from "./labels.ts";
import { insideOf, SIZES, Vehicles, inside, modelFaults, unpackStreets, type ModelInfo, type VehiclesData } from "./vehicles.ts";
import type { TransitData } from "./sim/transit.ts";

const U = 0.25;
// two roads meeting at a junction; the first climbs 10 m over 400 m (a ramp onto a deck), the second is flat
function network(): VehiclesData {
  const line = (x0: number, y0: number, x1: number, y1: number, n: number) => {
    const p: number[] = [];
    for (let i = 0; i <= n; i++) p.push((x0 + (x1 - x0) * i / n) / U, -(y0 + (y1 - y0) * i / n) / U);
    return p;
  };
  const s = (L: number, n: number) => Array.from({ length: n + 1 }, (_, i) => (L * i / n) / U);
  return {
    unit_m: U, origin_en: [70000, 65000],
    edges: [
      { m: "road", st: "bridge", s: s(400, 20), z: Array.from({ length: 21 }, (_, i) => 300 + i * 0.5), id: "a" },
      { m: "road", st: "ground", s: s(300, 15), z: Array(16).fill(310), id: "b" },
      { m: "tram", st: "ground", s: s(400, 20), z: Array.from({ length: 21 }, (_, i) => 290 + i * 0.25), id: "t" },
    ],
    roads: [
      { id: 0, k: "secondary", o: false, b: true, p: line(0, 0, 400, 0, 20), w: 7 },
      { id: 1, k: "secondary", o: false, p: line(400, 0, 400, 300, 15), w: 7 },
    ],
  };
}

function tram(): TransitData {
  const p: number[] = [];
  for (let i = 0; i <= 20; i++) p.push((i * 20) / U, -40 / U);
  return { shapes: [p], runs: [[[2, 0, 400 / U]]], tunnels: [],
    trips: [{ s: 0, k: "tram", n: "T1", t: [[36000, 36000, 0], [36100, 36100, 400 / U]], d: 1 }] };
}

test("cars drive on the graph at their edge's profile height, with no jump between frames", () => {
  const v = new Vehicles(network(), tram(), 3);
  const last = new Map<number, number>();
  let n = 0, worst = 0;
  for (let f = 0; f < 30 * 120; f++) {
    v.step(1 / 30, 8.5);
    for (const c of v.traffic.cars()) {
      const z = v.carZ(c);
      // the height of the point of the road under the car
      const x = c.x * U;
      const want = c.rid === 0 ? 300 + Math.min(Math.max(x, 0), 400) / 400 * 10 : 310;
      assert.ok(Math.abs(z - want) < 0.6, `car on road ${c.rid} at x ${x}: z ${z} vs ${want}`);
      const p = last.get(c.id);
      if (p !== undefined) { worst = Math.max(worst, Math.abs(z - p)); n++; }
      last.set(c.id, z);
    }
  }
  assert.ok(n > 100, "cars moved");
  assert.ok(worst <= 0.5, `largest height step between frames ${worst}`);
});

test("a vehicle faces the way it drives where two roads join on a bend", () => {
  // one street drawn as two roads that meet at a bend of 4 degrees: their lanes' ends lie side by side there, a few
  // centimetres apart, and the move between them points along the road on the outside of the bend and back along
  // it on the inside (in the René Konen tunnel: across it)
  const d = network();
  d.edges = [{ m: "road", st: "ground", s: [0, 200 / U], z: [300, 300], id: "a" },
    { m: "road", st: "ground", s: [0, Math.hypot(200, 14) / U], z: [300, 300], id: "b" }];
  d.roads = [{ id: 0, k: "secondary", o: false, p: [0, 0, 200 / U, 0], w: 7 },
    { id: 1, k: "secondary", o: false, p: [200 / U, 0, 400 / U, -14 / U], w: 7 }];
  const v = new Vehicles(d, { shapes: [], runs: [], tunnels: [], trips: [] }, 3);
  const turn = (a: number) => Math.abs(Math.atan2(Math.sin(a), Math.cos(a)));
  const last = new Map<number, [number, number]>();
  let n = 0, worst = 0;
  for (let f = 0; f < 30 * 240; f++) {
    v.step(1 / 30, 8.5);
    for (const c of v.traffic.cars()) {
      const p = last.get(c.id);
      last.set(c.id, [c.x, c.y]);
      if (!p || Math.abs(c.x * U - 200) > 20) continue;        // the joint and the 20 m to either side of it
      const dx = c.x - p[0], dy = c.y - p[1];
      if (Math.hypot(dx, dy) * U < 0.1) continue;              // standing
      worst = Math.max(worst, turn(c.headingScreenRad - Math.atan2(dy, dx)));
      n++;
    }
  }
  assert.ok(n > 500, `cars drove over the joint (${n} samples)`);
  assert.ok(worst <= 0.3, `a car is turned ${worst.toFixed(2)} rad from the way it drives`);
});

test("trams run on their matched run and take its profile", () => {
  const v = new Vehicles(network(), tram(), 3);
  v.update(36050, 1, true);
  const t = v.samples.filter((s) => s.kind.startsWith("tram"));
  assert.ok(t.length >= 1, "a tram is out");
  for (const s of t) {
    assert.ok(Math.abs(s.y - 40) < 1e-6, "on its track");
    assert.ok(Math.abs(s.z - (290 + s.x / 400 * 5)) < 0.05, `z ${s.z} at ${s.x}`);
  }
});

test("a vehicle lies along its way: it rises along its heading as its road or track does", () => {
  const v = new Vehicles(network(), tram(), 3);
  for (let f = 0; f < 600; f++) v.step(0.1, 8.5);
  v.update(36050, 1, true);
  let up = 0, down = 0, flat = 0;
  v.samples.forEach((s, i) => {
    assert.equal(v.tilt[i], Math.fround(s.tilt));
    if (s.kind.startsWith("tram")) {
      // the tram climbs 5 m in 400 m eastwards; its last section is turned round, and so faces down the line
      const want = Math.cos(s.h) > 0 ? 0.0125 : -0.0125;
      assert.ok(Math.abs(s.tilt - want) < 1e-6, `${s.kind} heading ${s.h}: ${s.tilt}`);
      if (want > 0) up++; else down++;
    } else if (s.edge === 0 && s.x > 30 && s.x < 370 && Math.abs(Math.sin(s.h)) < 0.05) {
      // the road climbs 10 m in 400 m eastwards: up it one way, down it the other
      assert.ok(Math.abs(s.tilt - (Math.cos(s.h) > 0 ? 0.025 : -0.025)) < 1e-6, `car heading ${s.h}: ${s.tilt}`);
      flat++;
    } else if (s.edge === 1 && s.y > 30 && s.y < 270) assert.ok(Math.abs(s.tilt) < 1e-9, `on the level road: ${s.tilt}`);
  });
  assert.ok(up >= 1 && down === 1, `tram sections up ${up}, turned round ${down}`);
  assert.ok(flat >= 1, "cars on the ramp");
  // at the end of an edge the rise is that of what is left of it, not half of it
  assert.ok(Math.abs(v.edgeRise(0, 0, 10 / U) - 0.025) < 1e-9 && Math.abs(v.edgeRise(0, 400 / U, 10 / U) - 0.025) < 1e-9);
});

test("point in polygon", () => {
  const sq: [number, number][] = [[0, 0], [10, 0], [10, 10], [0, 10]];
  assert.ok(inside(sq, 5, 5));
  assert.ok(!inside(sq, 15, 5));
});

test("labels never overlap after decluttering", () => {
  const labels: Label[] = [];
  for (let i = 0; i < 200; i++) labels.push({ name: `place ${i}`, cat: "x", src: "x", px: (i * 37) % 500, py: (i * 53) % 400,
    depth: 0, prio: 1 + (i % 5) });
  const shown = declutter(labels, 1, (l) => [l.px, l.py], (l) => l.name.length * 7, () => false, { w: 600, h: 500 });
  assert.ok(shown.length > 10);
  for (let i = 0; i < shown.length; i++) for (let j = i + 1; j < shown.length; j++) assert.ok(!overlaps(shown[i].box, shown[j].box));
});

test("every vehicle says which model is its own and in which of its colours", () => {
  const models: ModelInfo[] = Object.entries(SIZES).map(([kind, size], i) =>
    ({ kind, first: i * 6, count: 6, size, colours: kind === "car" ? [[200, 50, 50], [50, 50, 200], [240, 240, 240]] : [] }));
  assert.deepEqual(modelFaults(models), []);
  const short = models.map((m) => m.kind === "bus" ? { ...m, size: [11, 2.55, 3.1] as [number, number, number] } : m).filter((m) => m.kind !== "van");
  assert.equal(modelFaults(short).length, 2);                    // a bus of another length, and no van
  const v = new Vehicles(network(), { stops: [], shapes: [], trips: [] } as unknown as TransitData, 5);
  v.setModels(models);
  for (let t = 0; t < 120; t += 0.1) v.step(0.1, 8);
  const n = v.update(8 * 3600, 1, true);
  assert.ok(n > 5);
  const car = models.findIndex((m) => m.kind === "car");
  const tints = new Set<string>();
  for (let i = 0; i < n; i++) {
    assert.equal(models[v.model[i]].kind, v.samples[i].kind);
    const t = [...v.tint.slice(i * 4, i * 4 + 4)].map((x) => Math.round(x * 255));
    if (v.model[i] === car) { assert.ok(models[car].colours.some((c) => c.every((x, k) => x === t[k]))); tints.add(t.join()); }
    else assert.deepEqual(t, [255, 255, 255, 255]);
  }
  assert.ok(tints.size > 1);                                     // not every car the same colour
});

test("a bus of the timetable comes onto the streets at its time, stands at its stop, and runs on its day only", () => {
  const d = network();
  const U2 = d.unit_m;
  const along: number[] = [];
  for (let i = 0; i <= 20; i++) along.push((i * 20) / U2, 0);
  const td: TransitData = { shapes: [along], runs: [[[0, 0, 400 / U2]]], tunnels: [],
    trips: [{ s: 0, k: "bus", n: "9", v: 1, d: 1, t: [[36000 - 60, 36000 - 60, -480 / U2], [36030, 36050, 200 / U2], [36200, 36200, 900 / U2]] }] };
  const v = new Vehicles(d, td, 3);
  assert.equal(v.busTrips.length, 1);
  // between the stop before its way and the first stop on it, 680 m in 90 s: at its way's start after 63.5 s
  assert.ok(Math.abs(v.busTrips[0].t0 - 36003.5) < 0.1, `at its way's start at ${v.busTrips[0].t0}`);
  let first = -1, stood = 0, most = 0;
  for (let sec = 35900; sec < 36120; sec += 0.1) {
    v.step(0.1, 10, sec, 1);
    const bus = v.traffic.cars().find((c) => c.type === "bus");
    most = Math.max(most, v.traffic.cars().filter((c) => c.type === "bus").length);
    if (bus && first < 0) first = sec;
    if (bus && Math.abs(bus.x * U2 - 200) < 8 && bus.braking && sec < 36050) stood++;
    if (bus && sec < 36049) assert.ok(bus.x * U2 < 212, `before its time it is not past its stop (${(bus.x * U2).toFixed(0)} m at ${sec.toFixed(0)})`);
  }
  assert.ok(first >= 36003.5 && first < 36010, `it came at ${first.toFixed(1)}`);
  assert.ok(stood > 20, "it stood at its stop");
  assert.equal(v.busStats.put, 1);
  assert.equal(most, 1, "and no bus came by chance");
  // another day type: no bus
  const w = new Vehicles(network(), td, 3);
  for (let sec = 35990; sec < 36020; sec += 0.1) w.step(0.1, 10, sec, 2);
  assert.equal(w.busStats.put, 0);
});

test("a vehicle's lamps: a cone ahead of its front, a red glow behind it, a blue lamp that flashes", async () => {
  const { vehicleLights, duskFactor, LIGHT_FLOATS, HEAD, TAIL, BLUE } = await import("./lights.ts");
  const L = { lamp_reach_m: 14, lamp_rgb: [1, 0.8, 0.5], lamp: 1, head_reach_m: 24, head_cone_deg: 20, head_height_m: 0.7, head_rgb: [1, 1, 0.8], head: 1,
    tail_reach_m: 3.5, tail_rgb: [1, 0, 0], tail: 0.5, blue_reach_m: 16, blue_rgb: [0, 0, 1], blue: 1, dusk_deg: [-1, 5] as [number, number], bands: 4, banded: 0.3, lift: 0.1 };
  assert.equal(duskFactor(L, 30), 0);
  assert.equal(duskFactor(L, -10), 1);
  assert.ok(duskFactor(L, 2) > 0 && duskFactor(L, 2) < 1);
  // a car at (100, 50), ground at 300 m, heading north; a tram's leading section; a car in a tunnel; one on a call
  const veh = { count: 4, inst: new Float32Array([100, 50, 300, Math.PI / 2, 0, 0, 0, 0, 5, 5, 5, 0, 200, 0, 10, 0]),
    size: new Float32Array([4.4, 1.8, 1.45, 0, 9.5, 2.65, 3.6, 0, 4.4, 1.8, 1.45, 0, 4.7, 1.85, 1.5, 0]),
    deep: new Uint8Array([0, 0, 1, 0]), lamps: new Uint8Array([HEAD | TAIL, HEAD, HEAD | TAIL, HEAD | TAIL | BLUE]) };
  const out = new Float32Array(LIGHT_FLOATS * 16);
  const n = vehicleLights(L, veh, 0.1, out, 0);
  assert.equal(n, 2 + 1 + 0 + 3, "two for the car, one for the tram, none in the tunnel, three on a call");
  const lamp = (i: number) => Array.from(out.subarray(i * LIGHT_FLOATS, (i + 1) * LIGHT_FLOATS));
  const head = lamp(0), tail = lamp(1);
  assert.ok(Math.abs(head[0] - 100) < 1e-4 && Math.abs(head[1] - 52.2) < 1e-4 && Math.abs(head[2] - 300.7) < 1e-4, "at its front, 0.7 m up");
  assert.ok(head[5] > 0.99 && head[6] < 0 && Math.abs(head[4]) < 1e-6, "pointing the way it drives, a little down");
  assert.ok(Math.abs(head[7] - Math.cos(20 * Math.PI / 180)) < 1e-6);
  assert.ok(tail[1] < 50 - 2.2 && tail[7] === -2 && tail[8] === 1 && tail[9] === 0, "a red glow behind it, all round");
  // the blue lamp is off for the next quarter of a second
  assert.equal(vehicleLights(L, veh, 0.3, out, 0), 5);
  // nothing for a lamp that cannot light anything on the screen
  assert.equal(vehicleLights(L, veh, 0.1, out, 0, () => false), 0);
});

test("labels by tier: far out only the famous and the quarters, codes never, a place named twice once", async () => {
  const { tier, maxTier } = await import("./labels.ts");
  const L = (name: string, src: string, cat: string, prio: number, slug?: string, px = 0, py = 0): Label =>
    ({ name, src, cat, prio, slug, px, py, depth: 0 });
  assert.equal(tier(L("Grand Ducal Palace", "landmark", "government", 1, "grand-ducal-palace")), 1);
  assert.equal(tier(L("Grund", "quarter", "quarter", 3)), 1);
  assert.equal(tier(L("Cercle Cité", "landmark", "culture", 1, "cercle-cite")), 2);
  assert.equal(tier(L("Rue Large", "place", "street", 4)), 3);
  assert.equal(tier(L("Kaddish", "place", "culture", 4)), 4);
  assert.equal(tier(L("LB004", "place", "culture", 4)), 0);
  assert.equal(tier(L("Air", "place", "culture", 4)), 3 - 3 + 4);   // three letters stay
  assert.equal(tier(L("Eu", "place", "culture", 4)), 0);
  assert.equal(maxTier(0.08), 1);
  assert.equal(maxTier(2), 4);
  const two = [L("Mudam", "landmark", "culture", 1, "mudam", 100, 100), L("Mudam", "place", "culture", 1, undefined, 102, 101)];
  const shown = declutter(two, 1, (l) => [l.px * 3, l.py * 3], () => 40, () => false, { w: 2000, h: 2000 });
  assert.equal(shown.length, 1);
  assert.equal(shown[0].l.src, "landmark");
});

test("the outline asked by squares says what the outline says", () => {
  const ring: [number, number][] = [];
  for (let i = 0; i < 90; i++) { const a = i / 90 * 2 * Math.PI, r = 700 + 300 * Math.sin(a * 7) + (i % 5) * 40; ring.push([r * Math.cos(a), r * Math.sin(a)]); }
  const has = insideOf(ring);
  let n = 0;
  for (let x = -1200; x < 1200; x += 13.7) for (let y = -1200; y < 1200; y += 13.7) { const v = inside(ring, x, y); if (v) n++; assert.equal(has(x, y), v); }
  assert.ok(n > 1000);
});

test("made a little at a time, the traffic is the same", () => {
  const a = new Vehicles(network(), tram(), 3), b = new Vehicles(network(), tram(), 3, null, true);
  let steps = 0;
  while (!b.making.next().done) steps++;
  assert.ok(steps > 3);
  for (const v of [a, b]) for (let i = 0; i < 300; i++) v.step(0.1, 13);
  assert.deepEqual(a.traffic.cars(), b.traffic.cars());
});

test("in a wide area only the streets round the view have traffic", () => {
  const d = network(), far = structuredClone(d.roads[0]);
  const v0 = new Vehicles(d, tram(), 3), A = v0.area, U = d.unit_m;
  far.id = Math.max(...d.roads.map((r) => r.id)) + 1; far.p = far.p.map((c, i) => c + (i % 2 ? 0 : 6000 / U));
  const v = new Vehicles({ ...d, roads: [...d.roads, far] }, tram(), 3);
  for (let i = 0; i < 300; i++) v.step(0.1, 13, undefined, 1, A);
  assert.ok(v.traffic.cars().length > 0);
  assert.equal(v.traffic.busyRoad(d.roads[0].id), true); assert.equal(v.traffic.busyRoad(far.id), false);
  const all = { x0: v.area.x0, y0: v.area.y0, x1: v.area.x1, y1: v.area.y1 };
  v.step(0.1, 13, undefined, 1, all);
  assert.equal(v.traffic.busyRoad(far.id), true);
});

test("packed streets come back as they were (v2/three/light_files.py streets)", () => {
  const wound = { p: { dim: 2, n: [6, 0], d: [3558800, -3827976, -3558232, 3827480, 0, 0] }, s: { dim: 1, n: [3], d: [0, 752, 4] }, z: { dim: 1, n: [3], d: [29963, -29959, -2] } };
  const d = unpackStreets({ unit_m: 0.25, origin_en: [0, 0], roads: [{ id: 0, k: "primary" }, { id: 1 }], edges: [{ m: "road", st: "ground", id: "a" }], wound } as unknown as VehiclesData);
  assert.deepEqual(d.roads, [{ id: 0, k: "primary", p: [35588, -38279.76, 35593.68, -38284.72, 35599.36, -38289.68] }, { id: 1, p: [] }]);
  assert.deepEqual(d.edges[0].s, [0, 7.52, 15.08]);
  assert.deepEqual(d.edges[0].z, [299.63, 299.67, 299.69]);
  assert.equal("wound" in d, false);
});
