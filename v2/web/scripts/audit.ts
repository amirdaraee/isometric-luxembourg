// Headless audit of layer 12 (the simulation the viewer runs), for the gate checks in v2/checks/g1_checks.py:
//   node --experimental-strip-types scripts/audit.ts <release folder> <out folder> [sample seconds]
// Runs the traffic for a simulated weekday on the v2 graph (with the buses, trams, trains and the funicular of the
// timetable), writes every vehicle's box every <sample> seconds (samples.bin: float32 x 11 per vehicle: E, N
// local, z, heading, length, width, height, edge, kind code, sim second, rise along its heading), and measures the largest height change
// between two frames (1/30 s) for every car over a simulated hour and every tram and train over the day
// (jumps.json). Every second of the day it also counts the vehicles drawn whose boxes overlap (traffic: no vehicle
// in another), and it keeps how the buses kept their timetable and how many stuck vehicles were taken off.
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { Vehicles, collisions, inside, type Sample, type VehiclesData } from "../src/vehicles.ts";
import { prepareShapes, transitSections, type TransitData } from "../src/sim/transit.ts";

const [rel, out, sampleArg] = process.argv.slice(2);
const vd = JSON.parse(readFileSync(join(rel, "vehicles.json"), "utf8")) as VehiclesData;
const td = JSON.parse(readFileSync(join(rel, "transit.json"), "utf8")) as TransitData;
const SAMPLE = Number(sampleArg ?? 20);
const KIND: Record<string, number> = { car: 0, van: 1, bus: 2, police: 3, ambulance: 4, fire: 5, tram_end: 10, tram_mid: 11,
  train_cab: 20, train_coach: 21, train_loco: 22, funicular: 30 };

const idx = JSON.parse(readFileSync(join(rel, "index.json"), "utf8"));
const ring = (idx.polygon_en as [number, number][]).map(([e, n]) => [e - idx.camera.origin_en[0], n - idx.camera.origin_en[1]] as [number, number]);
const v = new Vehicles(vd, td, 20240607, ring);
v.traffic.serviceLog = [];
v.traffic.removedLog = [];
const rows: number[] = [];
const dt = 0.1;
let n = 0;
const t0 = Date.now();
// overlaps: per kind of pair and way of meeting, the seconds, and a few of the longest (a pair's seconds run on
// while it stays overlapped)
const tk = (k: string) => (k.startsWith("tram") ? "tram" : k.startsWith("train") ? "train" : k === "bus" || k === "funicular" ? k : "car");
const oneTrain = (a: Sample, b: Sample) => a.id >= 1_000_000 && b.id >= 1_000_000 && Math.floor(a.id / 1000) === Math.floor(b.id / 1000);
const open = new Map<string, { t0: number; s: number; cls: string; e: number; n: number }>();
const over = { vehicle_h: 0, seconds: 0, pairs: 0, by: {} as Record<string, number>, longest: [] as unknown[] };
const shut = (o: { t0: number; s: number; cls: string; e: number; n: number }) => {
  over.pairs++;
  over.longest.push({ sec: Math.round(o.t0), s: +o.s.toFixed(1), kind: o.cls, e: Math.round(o.e + idx.camera.origin_en[0]), n: Math.round(o.n + idx.camera.origin_en[1]) });
  over.longest.sort((p: any, q: any) => q.s - p.s);
  over.longest.length = Math.min(over.longest.length, 12);
};
let k = 0;
for (let sec = 0; sec < 86400; sec += dt, k++) {
  const hour = sec / 3600;
  v.step(dt, hour, sec, 1);
  const sampled = Math.abs(sec / SAMPLE - Math.round(sec / SAMPLE)) < dt / SAMPLE / 2;
  if (sampled || k % 10 === 0) v.update(sec, 1, true);
  if (sampled) {
    for (const s of v.samples) rows.push(s.x, s.y, s.z, s.h, s.L, s.W, s.H, s.edge, KIND[s.kind] ?? 0, sec, s.tilt);
    n++;
  }
  if (k % 10 === 0) {
    over.vehicle_h += v.samples.length / 3600;
    const live = new Set<string>();
    for (const [a, b] of collisions(v.samples, 0.15, oneTrain)) {
      let dh = Math.abs(a.h - b.h) % (2 * Math.PI);
      if (dh > Math.PI) dh = 2 * Math.PI - dh;
      const cls = [tk(a.kind), tk(b.kind)].sort().join("+") + (dh < 0.5 ? " same way" : dh > 2.6 ? " opposite" : " crossing");
      const key = a.id + "|" + b.id;
      live.add(key);
      const o = open.get(key) ?? open.set(key, { t0: sec, s: 0, cls, e: a.x, n: a.y }).get(key)!;
      o.s += 1; over.seconds += 1; over.by[cls] = (over.by[cls] ?? 0) + 1;
    }
    for (const [key, o] of open) if (!live.has(key)) { shut(o); open.delete(key); }
  }
}
for (const o of open.values()) shut(o);
const late = v.traffic.serviceLog.slice().sort((a, b) => a - b);
const stuck = v.traffic.removedLog.map((r) => ({ in: inside(ring, r.x * vd.unit_m, -r.y * vd.unit_m), bus: r.service }));
const traffic = { overlap: over,
  buses: { ...v.busStats, trips: v.busTrips.length, stops_left: late.length, early: late.filter((x) => x < -1).length,
    late_median_s: late.length ? late[late.length >> 1] : 0, late_p90_s: late.length ? late[Math.floor(late.length * 0.9)] : 0 },
  stuck: { all: stuck.length, in_area: stuck.filter((r) => r.in).length, buses: stuck.filter((r) => r.bus).length, why: v.traffic.removedWhy } };
writeFileSync(join(out, "samples.bin"), Buffer.from(new Float32Array(rows).buffer));

// frame-to-frame height jumps: cars over a busy simulated hour at 30 frames a second
const fr = 1 / 30;
const last = new Map<number, number>();
let carMax = 0, carN = 0, carWorst: unknown = null;
const v2 = new Vehicles(vd, td, 7, ring);
for (let s = 0; s < 600; s += 0.1) v2.step(0.1, 8.5);
for (let f = 0; f < 3600 * 30; f++) {
  v2.traffic.step(fr, v2.area, 1);
  for (const c of v2.traffic.cars()) {
    const z = v2.carZ(c);
    const p = last.get(c.id);
    if (p !== undefined) {
      const d = Math.abs(z - p);
      carN++;
      if (d > carMax) { carMax = d; carWorst = { id: c.id, rid: c.rid, x: c.x * vd.unit_m, y: -c.y * vd.unit_m, z, prev: p }; }
    }
    last.set(c.id, z);
  }
  if (f % 300 === 0) for (const id of [...last.keys()]) if (!v2.traffic.cars().some((c) => c.id === id)) last.delete(id);
}
// trams and trains: every trip of the day, each section's centre every frame while it runs
const shapes = prepareShapes(td, false);
let trMax = 0, trN = 0, trWorst: unknown = null;
for (const trip of td.trips) {
  const one: TransitData = { ...td, trips: [trip] };
  const t = trip.t;
  const prev = new Map<number, number>();
  for (let sec = t[0][0]; sec <= t[t.length - 1][1]; sec += fr) {
    const secs = transitSections(one, shapes, sec, 7, [-1e9, -1e9, 1e9, 1e9]);
    secs.forEach((s) => {
      const i = s.idx;
      if (s.way < 0) return;
      const z = v.edgeZ(s.way, s.s);
      const p = prev.get(i);
      if (p !== undefined) {
        const d = Math.abs(z - p);
        trN++;
        if (d > trMax) { trMax = d; trWorst = { trip: trip.n, shape: trip.s, edge: s.way, s: s.s, z, prev: p, sec }; }
      }
      prev.set(i, z);
    });
    for (const k of [...prev.keys()]) if (!secs.some((s) => s.idx === k)) prev.delete(k);
  }
}
writeFileSync(join(out, "jumps.json"), JSON.stringify({ frame_s: fr, cars: { max_m: carMax, frames: carN, worst: carWorst },
  transit: { max_m: trMax, frames: trN, worst: trWorst }, samples: n, sample_s: SAMPLE, rows: rows.length / 11,
  seconds: (Date.now() - t0) / 1000, stats: v.traffic.stats, traffic }));
console.log(JSON.stringify({ samples: n, vehicles: rows.length / 11, carMax, trMax, seconds: (Date.now() - t0) / 1000 }));
