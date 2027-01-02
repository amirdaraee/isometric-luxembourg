// Layer 12: v1's traffic simulation and transit on the v2 graph, lifted onto each edge's height profile.
// Positions come from the graph only (layer-12 rule 1): a car's height is its road's profile at the point of the
// road it is on; a tram or train section's is its track edge's profile. The boxes are depth-tested per pixel by
// the compositor (rule 2). No DOM here, so the headless audit (scripts/audit.ts) runs it in Node.

import { Traffic, type RoadLine, type Service, type TrafficOptions, type Spread } from "./sim/traffic.ts";
import { at, prepareShapes, transitSections, wayAt, type Shape, type TransitData } from "./sim/transit.ts";
import type { TunnelIndex } from "./tunnels.ts";

export interface EdgeProfile { m: string; st: string; s: number[]; z: number[]; id: string }
export interface VehiclesData { unit_m: number; origin_en: [number, number]; edges: EdgeProfile[]; roads: RoadLine[]; /** kept in a world's packed file (scripts/lanes.ts) */ spread?: Spread }

/** Lists of numbers as how each step changes, in hundredths (v2/three/light_files.py wound). */
interface Wound { dim: number; n: number[]; d: number[] }
/** The lists again. */
function unwind({ dim, n, d }: Wound): number[][] {
  let at = 0;
  return n.map((len) => {
    const out = new Array<number>(len), v = [0, 0], s = [0, 0];
    for (let i = 0; i < len; i++) { const a = i % dim; s[a] += d[at++]; v[a] += s[a]; out[i] = v[a] / 100; }
    return out;
  });
}
/** The streets with their lines and heights written out: a three.js world's are packed (v2/three/light_files.py streets). */
export function unpackStreets(d: VehiclesData & { wound?: { p: Wound; s: Wound; z: Wound } }): VehiclesData {
  if (!d.wound) return d;
  const { wound, ...rest } = d, p = unwind(wound.p), s = unwind(wound.s), z = unwind(wound.z);
  return { ...rest, roads: d.roads.map((r, i) => ({ ...r, p: p[i] })), edges: d.edges.map((e, i) => ({ ...e, s: s[i], z: z[i] })) };
}

/** Parking (Vehicles.setParking): the kinds of street, the room a car takes along the kerb, the share of places
 * taken, how far from a way's ends none park, how far outside the lanes a parked car's middle is, the least width of
 * way with parking, and the least width of a two-way street with it on both sides (m). */
export const PARK_KINDS = new Set(["residential", "unclassified", "tertiary"]);     // not a living street: the Corniche is one
export const PARK_SLOT_M = 6.0, PARK_SHARE = 0.55, PARK_END_M = 12.0, PARK_OUT_M = 1.0, PARK_MIN_W_M = 4.5, PARK_BOTH_M = 6.5;

export const SIZES: Record<string, [number, number, number]> = {
  car: [4.4, 1.8, 1.45], van: [5.4, 2.0, 2.2], bus: [12.0, 2.55, 3.1], police: [4.7, 1.85, 1.5],
  ambulance: [5.9, 2.1, 2.6], fire: [8.5, 2.5, 3.2], tram_end: [9.5, 2.65, 3.6], tram_mid: [8.7, 2.65, 3.6],
  train_cab: [26.8, 2.9, 4.6], train_coach: [26.8, 2.9, 4.6], train_loco: [19.0, 2.9, 4.6], funicular: [14.0, 2.4, 2.9],
};
const COLOUR: Record<string, number> = { car: 0, van: 2, bus: 1, police: 6, ambulance: 2, fire: 5, tram_end: 4,
  tram_mid: 4, train_cab: 5, train_coach: 6, train_loco: 5, funicular: 7 };

/** Busy factor of v1's viewer by the hour (web/src/components/Overlay.tsx). */
export function busyAt(hr: number): number {
  return hr < 5 ? 0.12 : hr < 6.5 ? 0.35 : hr < 9.5 ? 1 : hr < 16 ? 0.75 : hr < 19 ? 1 : hr < 22 ? 0.5 : 0.25;
}

/** A model of the release (models.json, v2/layers/models.py): where its vertices are in the mesh, the size the
 * simulation moves it by, and the colours an instance may have (none: one livery). */
export interface ModelInfo { kind: string; first: number; count: number; size: [number, number, number]; colours: number[][];
  /** it tapers to a point: its shadow is a cone's (an obelisk) */
  cone?: boolean;
  /** several things apart: each casts its own shadow (rows of middle x, y, length, width, height, and 0 a box, 1 a cone, 3 rods and air) */
  cast?: number[][] | null;
  /** its turning parts (gl/compositor.ts ModelTurn); a model of a release before them has none */
  turns?: { pivot: number[]; axis: number[]; rad_s: number; anchor: number[] | null }[] }

/** The models of the vehicles the simulation knows, checked against its own sizes: a model of another length
 * would be drawn through the vehicle in front of it. Returns what is wrong (nothing: []). */
export function modelFaults(models: ModelInfo[]): string[] {
  const out: string[] = [];
  for (const [kind, sz] of Object.entries(SIZES)) {
    const m = models.find((x) => x.kind === kind);
    if (!m) out.push(`no model of a ${kind}`);
    else if (m.size.some((v, i) => Math.abs(v - sz[i]) > 1e-6)) out.push(`the model of a ${kind} is ${m.size} and the simulation's is ${sz}`);
  }
  return out;
}

export interface Sample {
  id: number; kind: string; x: number; y: number; z: number; h: number; L: number; W: number; H: number;
  edge: number; tunnel: boolean; bridge: boolean;
  deep: boolean;            // in a tunnel past its portal (tunnel view draws it in the tube)
  tilt: number;             // the rise of its way along its heading (m per m): it lies along its way
}

/** A vehicle's box in the plan: its middle (m), heading (rad), length and width (m), height of its ground (m). */
export interface Box { id: number; x: number; y: number; z: number; h: number; L: number; W: number }

/**
 * The pairs of boxes that overlap in the plan on the same level (their grounds within 2.5 m: a bridge over a road
 * is not a collision), each box taken `skin` metres smaller all round, so that touching is not overlapping.
 * `same(a, b)`: the two belong together (sections of one tram) and are not compared.
 */
export function collisions<T extends Box>(boxes: T[], skin = 0.15, same: (a: T, b: T) => boolean = () => false): [T, T][] {
  const corners = (s: Box) => {
    const c = Math.cos(s.h), n = Math.sin(s.h), l = s.L / 2 - skin, w = s.W / 2 - skin;
    return [[l, w], [l, -w], [-l, -w], [-l, w]].map(([a, b]) => [s.x + a * c - b * n, s.y + a * n + b * c]);
  };
  const apart = (A: number[][], B: number[][]) => {
    for (const P of [A, B]) for (let i = 0; i < 4; i++) {
      const j = (i + 1) % 4, nx = P[j][1] - P[i][1], ny = P[i][0] - P[j][0];
      let a0 = Infinity, a1 = -Infinity, b0 = Infinity, b1 = -Infinity;
      for (const p of A) { const d = p[0] * nx + p[1] * ny; a0 = Math.min(a0, d); a1 = Math.max(a1, d); }
      for (const p of B) { const d = p[0] * nx + p[1] * ny; b0 = Math.min(b0, d); b1 = Math.max(b1, d); }
      if (a1 <= b0 || b1 <= a0) return true;
    }
    return false;
  };
  const cs = boxes.map(corners), out: [T, T][] = [];
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
    const a = boxes[i], b = boxes[j], reach = (a.L + b.L) / 2 + 2;
    if (Math.abs(a.x - b.x) > reach || Math.abs(a.y - b.y) > reach || Math.abs(a.z - b.z) > 2.5 || same(a, b)) continue;
    if (!apart(cs[i], cs[j])) out.push([a, b]);
  }
  return out;
}

/** Point in polygon (ray casting); ring as [x, y][]. */
export function inside(ring: [number, number][], x: number, y: number): boolean {
  let c = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c;
  }
  return c;
}

/** What is in view, in sim units. */
export interface Look { x0: number; y0: number; x1: number; y1: number }
const WIDE_M = 4000;

/** inside(), for many points again and again: a square of CELL m that the outline does not touch is asked once. The
 * city's outline has 2,300 points, and every vehicle asks at every frame. */
export function insideOf(ring: [number, number][]): (x: number, y: number) => boolean {
  const CELL = 64, key = (i: number, j: number) => (i + 50000) * 100000 + (j + 50000), cut = new Set<number>(), known = new Map<number, boolean>();
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [ax, ay] = ring[i], [bx, by] = ring[j];
    for (let a = Math.floor(Math.min(ax, bx) / CELL); a <= Math.floor(Math.max(ax, bx) / CELL); a++)
      for (let b = Math.floor(Math.min(ay, by) / CELL); b <= Math.floor(Math.max(ay, by) / CELL); b++) cut.add(key(a, b));
  }
  return (x, y) => {
    const k = key(Math.floor(x / CELL), Math.floor(y / CELL));
    if (cut.has(k)) return inside(ring, x, y);
    let v = known.get(k);
    if (v === undefined) known.set(k, v = inside(ring, x, y));
    return v;
  };
}

function interp(xs: number[], ys: number[], x: number): number {
  const n = xs.length;
  if (x <= xs[0]) return ys[0];
  if (x >= xs[n - 1]) return ys[n - 1];
  let lo = 0, hi = n - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (xs[m] <= x) lo = m; else hi = m; }
  const t = (x - xs[lo]) / (xs[hi] - xs[lo] || 1);
  return ys[lo] + (ys[hi] - ys[lo]) * t;
}

export class Vehicles {
  traffic!: Traffic;
  shapes!: Shape[];
  roadById = new Map<number, RoadLine & { cum: number[] }>();
  area!: { x0: number; y0: number; x1: number; y1: number };
  inst = new Float32Array(4 * 4096);
  size = new Float32Array(4 * 4096);
  count = 0;
  samples: Sample[] = [];
  /** Tunnel view: per vehicle, 1 when it is in a tunnel past its portal (needs `tunnels`). */
  deep = new Uint8Array(4096);
  /** Per vehicle, the rise of its way along its heading (m per m). A vehicle lies along its way: drawn level, a bus
   * on a ramp of one in ten stood 0.6 m into the road at one end and as far over it at the other, and the
   * funicular's cabin went through the roof of its tunnel. */
  tilt = new Float32Array(4096);
  /** Per vehicle, its model and its own colour (r g b, scale 1), once the release's models are known. */
  model = new Uint8Array(4096);
  tint = new Float32Array(4 * 4096);
  /** Per vehicle, its lamps (the compositor's VehicleInstances.lamps): 1 headlamps at its front, 2 tail lamps at
   * its rear, 4 a blue lamp flashing (a vehicle on a call). */
  lamps = new Uint8Array(4096);
  private models: ModelInfo[] = [];
  private modelOf = new Map<string, number>();
  tunnels: TunnelIndex | null = null;

  /** The area's outline in local metres (E, N relative to the camera origin): vehicles are drawn inside it. */
  ring: [number, number][] | null = null;
  private within: { ring: [number, number][]; has: (x: number, y: number) => boolean } | null = null;

  data: VehiclesData;
  transit: TransitData;

  /** Cars parked along the streets (sim units, its screen heading, its ground z, its colour's number), once
   * setParking() has placed them. */
  parked: { x: number; y: number; z: number; hs: number; variant: number; rid: number }[] = [];

  /** Park cars along the streets (the owner, 4 Dec 2026: "Cars parked in the street"): on the streets people live
   * on and the small ones (residential, unclassified, tertiary; not a living street, where people walk), at the kerb just outside the way's
   * lanes, one every PARK_SLOT_M, PARK_SHARE of the places taken; none near a junction, on a bridge or in a tunnel,
   * and none where `blocked(le, ln, z)` (local metres: a building, a wall, a bridge in the height map, or ground that is
   * not at the street's height z: a rock face, a bank; the owner, 24 Dec 2026: "a house is in the cliffs", two vans) is under it.
   * Two-way streets wider than PARK_BOTH_M have cars on both sides, the others on their right side only. */
  setParking(blocked: (le: number, ln: number, z: number) => boolean) {
    const U = this.data.unit_m, out: typeof this.parked = [];
    let seed = 99173;
    const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
    for (const r of this.data.roads) {
      if (!PARK_KINDS.has(r.k ?? "") || r.b || r.t || (r.a !== undefined && (r.a & 1) === 0)) continue;   // cars may go there
      const w = r.w ?? 6.5;
      if (w < PARK_MIN_W_M) continue;
      const sides = !r.o && w >= PARK_BOTH_M ? [1, -1] : [1];
      const R = this.roadById.get(r.id)!, len = R.cum[R.cum.length - 1] * U;
      for (const side of sides) {
        for (let d = PARK_END_M; d <= len - PARK_END_M; d += PARK_SLOT_M) {
          if (rnd() > PARK_SHARE) continue;
          const sd = d / U;
          let i = 1;
          while (i < R.cum.length - 1 && R.cum[i] < sd) i++;
          const a = R.cum[i - 1], b = R.cum[i], f = b > a ? (sd - a) / (b - a) : 0;
          const x0 = r.p[2 * i - 2], y0 = r.p[2 * i - 1], x1 = r.p[2 * i], y1 = r.p[2 * i + 1];
          const tl = Math.hypot(x1 - x0, y1 - y0) || 1, tx = (x1 - x0) / tl, ty = (y1 - y0) / tl;
          const off = (w / 2 + PARK_OUT_M) / U * side;
          const x = x0 + (x1 - x0) * f - ty * off, y = y0 + (y1 - y0) * f + tx * off;
          const le = x * U, ln = -y * U;
          // the car's corners and middle: nothing that stands is there
          const ca = Math.cos(Math.atan2(-ty, tx)), sa = Math.sin(Math.atan2(-ty, tx));
          const z = this.roadZ(r.id, x0 + (x1 - x0) * f, y0 + (y1 - y0) * f);
          let free = true;
          for (const [u, v] of [[0, 0], [2.2, 0.9], [2.2, -0.9], [-2.2, 0.9], [-2.2, -0.9]]) {
            if (blocked(le + u * ca - v * sa, ln + u * sa + v * ca, z)) { free = false; break; }
          }
          if (!free) continue;
          out.push({ x, y, z, hs: Math.atan2(ty, tx) + (side < 0 ? Math.PI : 0),
            variant: Math.floor(rnd() * 64), rid: r.id });
        }
      }
    }
    this.parked = out;
  }

  /** ring: the area's outline in local metres (E, N from the camera origin), when known from the start: beyond it
   * the traffic leaves (Traffic's ring). slow: `making` is run by the caller, a little at a time: a city's streets
   * take seconds, and the page would stand still. Nothing else may be asked before it is done. */
  constructor(data: VehiclesData, transit: TransitData, seed = 20240607, ring: [number, number][] | null = null, slow = false, lights?: TrafficOptions["lights"]) {
    this.lights = lights;
    this.ring = ring;
    this.data = data;
    this.transit = transit;
    this.making = this.make(seed, ring);
    if (!slow) while (!this.making.next().done);
  }
  readonly making: Generator<void>;
  private lights: TrafficOptions["lights"];

  private *make(seed: number, ring: [number, number][] | null): Generator<void> {
    const { data, transit } = this;
    for (const r of data.roads) {
      const cum = [0];
      for (let i = 2; i < r.p.length; i += 2) cum.push(cum[cum.length - 1] + Math.hypot(r.p[i] - r.p[i - 2], r.p[i + 1] - r.p[i - 1]));
      this.roadById.set(r.id, { ...r, cum });
    }
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const r of data.roads) for (let i = 0; i < r.p.length; i += 2) {
      x0 = Math.min(x0, r.p[i]); x1 = Math.max(x1, r.p[i]); y0 = Math.min(y0, r.p[i + 1]); y1 = Math.max(y1, r.p[i + 1]);
    }
    this.area = { x0, y0, x1, y1 };
    yield;
    this.shapes = prepareShapes(transit, false);
    yield;
    for (const t of transit.trips) if (t.k !== "bus") this.railShapes.add(t.s);
    this.prepareBuses();
    yield;
    // the buses are the timetable's when it has any (v1: one vehicle in twenty on a main road, by chance)
    this.traffic = new Traffic(data.roads, { seed, mpp: data.unit_m, maxCars: 900, rails: () => this.streetRails(), buses: !this.busTrips.length, slow: true, lights: this.lights, spread: data.spread,
      level: (rid, x, y) => this.roadZ(rid, x, y),
      ring: ring ? ring.map(([e, n]) => [e / data.unit_m, -n / data.unit_m] as [number, number]) : undefined });
    yield* this.traffic.making;
    this.crossings = yield* this.findCrossings();
    yield;
    this.traffic.setCrossings(this.crossings);
  }

  /** The stretches of the trams' and trains' ways that lie within 8 m of a road and at its height (sim units):
   * rails in or beside a street. Each stretch once, however many runs pass over it. */
  private streetRails(): { lines: number[][]; z: number[][] } {
    const U = this.data.unit_m, near = 8 / U, cell = 200, grid = new Map<number, number[]>(), pts: number[] = [];
    const key = (cx: number, cy: number) => (cx + 50000) * 100000 + (cy + 50000);
    for (const r of this.data.roads) for (let i = 0; i < r.p.length; i += 2) {
      const kk = key(Math.floor(r.p[i] / cell), Math.floor(r.p[i + 1] / cell));
      (grid.get(kk) ?? grid.set(kk, []).get(kk)!).push(pts.length / 3);
      pts.push(r.p[i], r.p[i + 1], r.id);
    }
    const seen = new Set<string>(), out: number[][] = [], outZ: number[][] = [];
    for (const [si, sh] of this.shapes.entries()) {
      if (!this.railShapes.has(si)) continue;
      let run: number[] = [], runZ: number[] = [];
      const zAt = (k: number) => { const w = wayAt(sh, sh.cum[k]); return w ? this.edgeZ(w.id, w.s) : 0; };
      const q = sh.q;
      for (let i = 0; i + 3 < q.length; i += 2) {
        const mx = (q[i] + q[i + 2]) / 2, my = (q[i + 1] + q[i + 3]) / 2;
        const tag = `${Math.round(mx / 8)},${Math.round(my / 8)},${Math.round(Math.atan2(q[i + 3] - q[i + 1], q[i + 2] - q[i]) * 4)}`;
        let ok = !seen.has(tag);
        if (ok) {
          // a road at this height within reach: its nearest vertex first, then the road's own line
          ok = false;
          const w = wayAt(sh, (sh.cum[i / 2] + sh.cum[i / 2 + 1]) / 2), z = w ? this.edgeZ(w.id, w.s) : 0;
          const cx = Math.floor(mx / cell), cy = Math.floor(my / cell), tried = new Set<number>();
          for (let a = -1; a <= 1 && !ok; a++) for (let b = -1; b <= 1 && !ok; b++) for (const k of grid.get(key(cx + a, cy + b)) ?? []) {
            const rid = pts[k * 3 + 2];
            if (tried.has(rid) || Math.hypot(pts[k * 3] - mx, pts[k * 3 + 1] - my) > 4 * cell) continue;
            tried.add(rid);
            const r = this.roadById.get(rid)!, s0 = this.roadS(rid, mx, my);
            let j = 0;
            while (j < r.cum.length - 2 && r.cum[j + 1] < s0) j++;
            const L = r.cum[j + 1] - r.cum[j] || 1, f = Math.min(1, Math.max(0, (s0 - r.cum[j]) / L));
            const px = r.p[2 * j] + (r.p[2 * j + 2] - r.p[2 * j]) * f, py = r.p[2 * j + 1] + (r.p[2 * j + 3] - r.p[2 * j + 1]) * f;
            if (Math.hypot(px - mx, py - my) < near + (r.w ?? 6) / 2 / U && Math.abs(this.roadZ(rid, mx, my) - z) < 1.5) { ok = true; break; }
          }
          seen.add(tag);
        }
        if (ok) { if (!run.length) { run.push(q[i], q[i + 1]); runZ.push(zAt(i / 2)); } run.push(q[i + 2], q[i + 3]); runZ.push(zAt(i / 2 + 1)); }
        else if (run.length) { out.push(run); outZ.push(runZ); run = []; runZ = []; }
      }
      if (run.length) { out.push(run); outZ.push(runZ); }
    }
    return { lines: out, z: outZ };
  }

  /** Where rails cross a road at the road's own height (sim units), with the rails' direction: level crossings. */
  crossings: { x: number; y: number; tx: number; ty: number }[] = [];

  private *findCrossings(): Generator<void, { x: number; y: number; tx: number; ty: number }[]> {
    let turn = 0;
    const cell = 200, grid = new Map<number, number[]>(), segs: number[] = [];      // road segments: x0 y0 x1 y1 rid
    const key = (cx: number, cy: number) => (cx + 50000) * 100000 + (cy + 50000);
    for (const r of this.data.roads) for (let i = 0; i + 3 < r.p.length; i += 2) {
      if (++turn % 2000 === 0) yield;
      const k = segs.length / 5;
      segs.push(r.p[i], r.p[i + 1], r.p[i + 2], r.p[i + 3], r.id);
      for (let cx = Math.floor(Math.min(r.p[i], r.p[i + 2]) / cell); cx <= Math.floor(Math.max(r.p[i], r.p[i + 2]) / cell); cx++)
        for (let cy = Math.floor(Math.min(r.p[i + 1], r.p[i + 3]) / cell); cy <= Math.floor(Math.max(r.p[i + 1], r.p[i + 3]) / cell); cy++) {
          const kk = key(cx, cy);
          (grid.get(kk) ?? grid.set(kk, []).get(kk)!).push(k);
        }
    }
    const out: { x: number; y: number; tx: number; ty: number }[] = [];
    for (const [si, sh] of this.shapes.entries()) {
      if (!this.railShapes.has(si)) continue;
      const q = sh.q;
      for (let i = 0; i + 3 < q.length; i += 2) {
        if (++turn % 200 === 0) yield;
        const ax = q[i], ay = q[i + 1], bx = q[i + 2], by = q[i + 3];
        const seen = new Set<number>();
        for (let cx = Math.floor(Math.min(ax, bx) / cell); cx <= Math.floor(Math.max(ax, bx) / cell); cx++)
          for (let cy = Math.floor(Math.min(ay, by) / cell); cy <= Math.floor(Math.max(ay, by) / cell); cy++)
            for (const k of grid.get(key(cx, cy)) ?? []) {
              if (seen.has(k)) continue;
              seen.add(k);
              const px = segs[k * 5], py = segs[k * 5 + 1], dx = segs[k * 5 + 2] - px, dy = segs[k * 5 + 3] - py;
              const den = dx * (by - ay) - dy * (bx - ax);
              if (Math.abs(den) < 1e-9) continue;
              const f = ((ax - px) * (by - ay) - (ay - py) * (bx - ax)) / den, g = ((ax - px) * dy - (ay - py) * dx) / den;
              if (f < 0 || f > 1 || g < 0 || g > 1) continue;
              const x = px + dx * f, y = py + dy * f;
              if (out.some((o) => Math.hypot(o.x - x, o.y - y) < 4)) continue;                 // the same rails, another run
              const w = wayAt(sh, sh.cum[i / 2] + g * (sh.cum[i / 2 + 1] - sh.cum[i / 2]));
              if (!w || Math.abs(this.edgeZ(w.id, w.s) - this.roadZ(segs[k * 5 + 4], x, y)) > 1.5) continue;   // a bridge over it, a tunnel under it
              out.push({ x, y, tx: bx - ax, ty: by - ay });
            }
      }
    }
    return out;
  }

  /** The crossings a tram is on at `sec`, or reaches within seven seconds: the cars keep off them. */
  private closeCrossings(sec: number, mask: number) {
    const shut = this.traffic.railClosed, X = this.crossings;
    shut.fill(0);
    if (!X.length) return;
    const box: [number, number, number, number] = [this.area.x0 - 2000, this.area.y0 - 2000, this.area.x1 + 2000, this.area.y1 + 2000];
    for (const ahead of [0, 2.3, 4.6, 7]) {
      for (const s of transitSections(this.transit, this.shapes, (sec + ahead) % 86400, mask, box)) {
        const L = (SIZES[s.type] ?? SIZES.tram_mid)[0] / this.data.unit_m / 2 + 12, W = 12;       // 3 m beyond it either way
        const c = Math.cos(s.h), n = Math.sin(s.h);
        for (let i = 0; i < X.length; i++) {
          const dx = X[i].x - s.x, dy = X[i].y - s.y;
          if (Math.abs(dx * c + dy * n) < L && Math.abs(dy * c - dx * n) < W) shut[i] = 1;
        }
      }
    }
  }

  /** The release's models: from now on every vehicle says which is its own, and in which of its colours. */
  setModels(models: ModelInfo[]) {
    this.models = models;
    this.modelOf = new Map(models.map((m, i) => [m.kind, i]));
  }

  /** Height of a point (sim units) on a road: its nearest point on the road's line, then the edge's profile. */
  roadZ(rid: number, x: number, y: number): number {
    const e = this.data.edges[rid];
    if (!this.roadById.has(rid) || !e) return 0;
    return interp(e.s, e.z, this.roadS(rid, x, y));
  }

  /** How far along its road (sim units) a point is: its nearest point on the road's line. */
  roadS(rid: number, x: number, y: number): number {
    const r = this.roadById.get(rid);
    if (!r) return 0;
    const p = r.p;
    let best = Infinity, bs = 0;
    for (let i = 0; i + 3 < p.length; i += 2) {
      const ax = p[i], ay = p[i + 1], dx = p[i + 2] - ax, dy = p[i + 3] - ay;
      const L2 = dx * dx + dy * dy || 1e-9;
      const t = Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / L2));
      const qx = ax + dx * t - x, qy = ay + dy * t - y, d = qx * qx + qy * qy;
      if (d < best) { best = d; bs = r.cum[i / 2] + Math.sqrt(L2) * t; this.dirX = dx; this.dirY = dy; }
    }
    return bs;
  }
  /** The direction of the road's line at the point roadS() found last (sim units, not of length one). */
  private dirX = 1; private dirY = 0;

  /** The rise of an edge's profile along its own direction (m per m), over the stretch `half` either side of s
   * (sim units): a vehicle's length, so that it does not nod at every kink of the profile. At the end of an edge
   * the stretch is what is left of it: the next edge goes on from there. */
  edgeRise(edge: number, s: number, half: number): number {
    const e = this.data.edges[edge];
    if (!e || e.s.length < 2) return 0;
    const n = e.s.length;
    let a = Math.max(e.s[0], s - half), b = Math.min(e.s[n - 1], s + half);
    if (b - a < 1e-6) { a = s <= e.s[0] ? e.s[0] : e.s[n - 2]; b = s <= e.s[0] ? e.s[1] : e.s[n - 1]; }
    return b - a < 1e-9 ? 0 : (interp(e.s, e.z, b) - interp(e.s, e.z, a)) / ((b - a) * this.data.unit_m);
  }

  /** A car's rise along its heading (hx, hy: sim units, y down): its road's, the way the car faces along it; across
   * a junction from the road it leaves to the road it enters, as its height. */
  carRise(c: { rid: number; rid0: number; u: number; x: number; y: number }, hx: number, hy: number, half: number): number {
    const one = (rid: number) => {
      if (!this.roadById.has(rid)) return 0;
      const s = this.roadS(rid, c.x, c.y);
      return this.edgeRise(rid, s, half) * (this.dirX * hx + this.dirY * hy < 0 ? -1 : 1);
    };
    const r1 = one(c.rid);
    if (c.rid0 < 0 || c.rid0 === c.rid) return r1;
    const r0 = one(c.rid0);
    return r0 + (r1 - r0) * c.u;
  }

  /** A car's height: on a lane, its road's profile; crossing a junction (whose box can join nodes up to 20 m
   * apart), from the road it leaves to the road it enters, in step with how far across it is. */
  carZ(c: { rid: number; rid0: number; u: number; x: number; y: number }): number {
    const z1 = this.roadZ(c.rid, c.x, c.y);
    if (c.rid0 < 0 || c.rid0 === c.rid) return z1;
    const z0 = this.roadZ(c.rid0, c.x, c.y);
    return z0 + (z1 - z0) * c.u;
  }

  edgeZ(edge: number, s: number): number {
    const e = this.data.edges[edge];
    return e ? interp(e.s, e.z, s) : 0;
  }

  /** The shapes trams and trains run on (the others are the buses' ways over the roads). */
  private railShapes = new Set<number>();

  // ---------------------------------------------------------------------------------------------- buses
  // A bus of the timetable is a vehicle of the traffic: it comes onto the streets where and when the timetable has
  // it reach the map, drives its line's way among the cars, by their rules, draws up at its stops and leaves each
  // no earlier than the timetable says. It can be late, as a bus can; it is never early.

  /** Per bus trip: its shape's way as road ids, the seconds of the day it reaches and leaves that way. */
  busTrips: { trip: TransitData["trips"][number]; t0: number; t1: number }[] = [];
  /** Per shape with buses: its way (road ids in order) and, per run of the shape, where in the way it is. */
  private busWay = new Map<number, { path: number[]; at: number[] }>();
  private busClock = -1;
  private busMask = 0;
  /** Buses there was no room for yet: the trip, its day's base, until when to try, and whether it is put where
   * the timetable has it now (true) or at the start of its way. */
  private busWaiting: { k: number; base: number; until: number; mid: boolean }[] = [];
  /** Counters: buses put on the streets, and those for which there was no room within two minutes. */
  busStats = { put: 0, missed: 0 };

  private prepareBuses() {
    const DRIVE = new Set(["motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential",
      "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link", "living_street"]);
    for (const trip of this.transit.trips) {
      if (trip.k !== "bus" || trip.t.length < 2) continue;
      const sh = this.shapes[trip.s];
      if (!sh || !sh.runs.length || trip.t[trip.t.length - 1][2] < trip.t[0][2]) continue;
      if (!this.busWay.has(trip.s)) {
        const path: number[] = [], where: number[] = [];
        for (const r of sh.runs) { if (path[path.length - 1] !== r.id) path.push(r.id); where.push(path.length - 1); }
        this.busWay.set(trip.s, { path, at: where });
        // a service road on a bus line (a bus station's loop) is the buses' as far as the traffic goes
        for (const id of path) { const r = this.roadById.get(id); if (r && !DRIVE.has(r.k ?? "")) r.a = ((r.a ?? 2) & ~5) | 2; }
      }
      const t0 = this.busTime(trip, 0), t1 = this.busTime(trip, sh.len);
      if (t1 > t0) this.busTrips.push({ trip, t0, t1 });
    }
    // the roads the traffic is built from are the data's own: carry the buses' roads over
    for (const r of this.data.roads) { const m = this.roadById.get(r.id); if (m && m.a !== r.a) r.a = m.a; }
  }

  /** When a bus trip is at distance d along its shape (seconds of the day; standing at a stop: when it leaves). */
  private busTime(trip: TransitData["trips"][number], d: number): number {
    const t = trip.t;
    if (d <= t[0][2]) return t[0][1] - (t[0][2] - d) * this.data.unit_m / 8;          // before its first stop: at 8 m/s
    for (let i = 1; i < t.length; i++) if (d <= t[i][2]) {
      const a = t[i - 1], b = t[i], f = (d - a[2]) / Math.max(b[2] - a[2], 1e-6);
      return d >= b[2] ? b[1] : a[1] + (b[0] - a[1]) * f;
    }
    const z = t[t.length - 1];
    return z[1] + (d - z[2]) * this.data.unit_m / 8;
  }

  /** Where along its shape a bus trip is at second s of the day, by the timetable. */
  private busDist(trip: TransitData["trips"][number], s: number): number {
    const t = trip.t;
    if (s <= t[0][1]) return t[0][2] - (t[0][1] - s) * 8 / this.data.unit_m;
    for (let i = 1; i < t.length; i++) if (s <= t[i][1]) {
      const a = t[i - 1], b = t[i];
      return s >= b[0] ? b[2] : a[2] + (b[2] - a[2]) * (s - a[1]) / Math.max(b[0] - a[1], 1);
    }
    const z = t[t.length - 1];
    return z[2] + (s - z[1]) * 8 / this.data.unit_m;
  }

  /** The bus of trip k as the traffic takes it, from distance d of its shape on, at second `sec` of its day. */
  private busService(k: number, d: number, sec: number): { svc: Service; at: { x: number; y: number } } | null {
    const { trip } = this.busTrips[k], sh = this.shapes[trip.s], way = this.busWay.get(trip.s)!;
    let ri = 0;
    while (ri < sh.runs.length - 1 && sh.runs[ri].d1 < d) ri++;
    const p0 = way.at[ri], stops: Service["stops"] = [];
    for (const [, dep, sd] of trip.t) {
      if (sd < d || sd > sh.len) continue;
      let rj = ri;
      while (rj < sh.runs.length - 1 && sh.runs[rj].d1 < sd) rj++;
      const [x, y] = at(sh, sd);
      stops.push({ i: way.at[rj] - p0, x, y, leave: this.traffic.t + (dep - sec) });
    }
    const [x, y] = at(sh, Math.max(d, 0));
    return { svc: { key: k, type: "bus", variant: trip.v ?? 0, path: way.path.slice(p0), fwd: sh.runs[ri].k > 0, stops }, at: { x, y } };
  }

  /** The buses that reach the map between the last step and this one; all that are on their way, when the clock
   * has been moved (or at the first step). */
  private buses(sec: number, mask: number, look?: Look) {
    if (!this.busTrips.length || this.traffic.t === 0) return;       // the traffic has no streets before its first step
    if (look) { this.muster(sec, mask, look); this.putBuses(sec, mask); return; }
    const jumped = this.busClock < 0 || mask !== this.busMask || Math.abs(sec - this.busClock) > 20 && Math.abs(sec - this.busClock) < 86380;
    if (jumped) {
      this.traffic.clearServices();
      this.busWaiting = [];
      for (let k = 0; k < this.busTrips.length; k++) {
        const b = this.busTrips[k];
        if (b.trip.d !== undefined && !(b.trip.d & mask)) continue;
        for (const base of [0, 86400]) {
          const s = sec + base;
          if (s <= b.t0 || s >= b.t1) continue;
          this.busWaiting.push({ k, base, until: this.traffic.t + 30, mid: true });
        }
      }
    } else {
      const last = this.busClock > sec ? this.busClock - 86400 : this.busClock;
      for (let k = 0; k < this.busTrips.length; k++) {
        const b = this.busTrips[k];
        if (b.trip.d !== undefined && !(b.trip.d & mask)) continue;
        for (const base of [0, 86400]) if (b.t0 > last + base && b.t0 <= sec + base) this.busWaiting.push({ k, base, until: this.traffic.t + 120, mid: false });
      }
    }
    this.putBuses(sec, mask);
  }

  private musterAt = -Infinity;
  private musterRegion = -1;
  /** Where only the streets round the view have traffic: once a second, the buses that the timetable has on them now
   * and that are not there. One comes in out of sight; in sight only when the view has just moved there. */
  private muster(sec: number, mask: number, look: Look) {
    const T = this.traffic, moved = T.regions !== this.musterRegion;
    const jumped = this.busClock < 0 || mask !== this.busMask || Math.abs(sec - this.busClock) > 20 && Math.abs(sec - this.busClock) < 86380;
    if (jumped) { T.clearServices(); this.busWaiting = []; }
    if (!jumped && !moved && T.t - this.musterAt < 1) return;
    this.musterAt = T.t; this.musterRegion = T.regions;
    this.busWaiting = this.busWaiting.filter((w) => T.busyRoad(this.busRoad(w.k, sec + w.base)));
    const there = T.onWay();
    for (const w of this.busWaiting) there.add(w.k);
    for (let k = 0; k < this.busTrips.length; k++) {
      const b = this.busTrips[k];
      if (there.has(k) || b.trip.d !== undefined && !(b.trip.d & mask)) continue;
      for (const base of [0, 86400]) {
        const s = sec + base;
        if (s <= b.t0 || s >= b.t1 || !T.busyRoad(this.busRoad(k, s))) continue;
        const [x, y] = at(this.shapes[b.trip.s], Math.max(this.busDist(b.trip, s), 0));
        if (!moved && !jumped && x > look.x0 && x < look.x1 && y > look.y0 && y < look.y1) continue;
        this.busWaiting.push({ k, base, until: T.t + (moved || jumped ? 3 : 30), mid: true });
      }
    }
  }

  /** The road a bus trip is on at second s of its day, by the timetable. */
  private busRoad(k: number, s: number): number {
    const { trip } = this.busTrips[k], R = this.shapes[trip.s].runs, d = this.busDist(trip, s);
    let i = 0;
    while (i < R.length - 1 && R[i].d1 < d) i++;
    return R[i].id;
  }

  /** Puts in those that wait, where there is room. */
  private putBuses(sec: number, mask: number) {
    for (let i = this.busWaiting.length - 1; i >= 0; i--) {
      const w = this.busWaiting[i], b = this.busTrips[w.k], s = sec + w.base;
      // at the start of its way, or at its first stop when its way begins there; or where the timetable has it now
      const inside = w.mid || b.trip.t[0][2] > 0;
      const one = s < b.t1 ? this.busService(w.k, w.mid ? this.busDist(b.trip, s) : Math.max(0, b.trip.t[0][2]), s) : null;
      const ok = !!one && this.traffic.addService(one.svc, inside ? one.at : undefined);
      if (ok) this.busStats.put++; else if (this.traffic.t > w.until) this.busStats.missed++;
      if (ok || this.traffic.t > w.until) this.busWaiting.splice(i, 1);
    }
    this.busClock = sec; this.busMask = mask;
  }

  /** One step of the traffic. With the clock (seconds of the day, the day's type) the buses of the timetable come
   * onto the streets and the trams close their crossings. look: what is in view (sim units); an area wider than
   * WIDE_M has traffic round it alone, as many cars to a street as a small area has. */
  step(dt: number, hour: number, secOfDay?: number, dayMask = 1, look?: Look) {
    const A = this.area, wide = Math.max(A.x1 - A.x0, A.y1 - A.y0) * this.data.unit_m > WIDE_M;
    const near = look && wide ? look : undefined;
    if (secOfDay !== undefined) { this.closeCrossings(secOfDay, dayMask); this.buses(secOfDay, dayMask, near); }
    this.traffic.step(dt, near ?? A, busyAt(hour));
  }

  /** Every vehicle now, as boxes for the compositor (and as samples for the audit). */
  update(secOfDay: number, dayMask: number, keepSamples = false): number {
    const U = this.data.unit_m;
    let n = 0;
    if (keepSamples) this.samples = [];
    const tun = this.tunnels;
    if (this.ring && this.within?.ring !== this.ring) this.within = { ring: this.ring, has: insideOf(this.ring) };
    const within = this.ring ? this.within!.has : null;
    // along: how far along its edge (sim units) the vehicle is, asked only for an edge that is a tube
    const put = (id: number, kind: string, x: number, y: number, z: number, hScreen: number, edge: number, tunnel: boolean, bridge: boolean,
      along: () => number, variant = 0, lamps = 3, rise = 0) => {
      const sz = SIZES[kind] ?? SIZES.car;
      if (n >= this.inst.length / 4) return;
      const le = x * U, ln = -y * U, h = -hScreen;
      if (within && !within(le, ln)) return;
      this.inst[n * 4] = le; this.inst[n * 4 + 1] = ln; this.inst[n * 4 + 2] = z; this.inst[n * 4 + 3] = h;
      this.size[n * 4] = sz[0]; this.size[n * 4 + 1] = sz[1]; this.size[n * 4 + 2] = sz[2]; this.size[n * 4 + 3] = COLOUR[kind] ?? 0;
      const mi = this.modelOf.get(kind) ?? this.modelOf.get("car") ?? 0;
      const cols = this.models[mi]?.colours;
      const col = cols && cols.length ? cols[variant % cols.length] : null;
      this.model[n] = mi;
      this.lamps[n] = lamps;
      this.tilt[n] = rise;
      this.tint[n * 4] = col ? col[0] / 255 : 1; this.tint[n * 4 + 1] = col ? col[1] / 255 : 1; this.tint[n * 4 + 2] = col ? col[2] / 255 : 1;
      this.tint[n * 4 + 3] = 1;
      const deep = !!tun && tun.has(edge) && tun.inside(edge, along() * U, sz[0] / 2);
      this.deep[n] = deep ? 1 : 0;
      if (keepSamples) this.samples.push({ id, kind, x: le, y: ln, z, h, L: sz[0], W: sz[1], H: sz[2], edge, tunnel, bridge, deep, tilt: rise });
      n++;
    };
    for (const c of this.traffic.cars()) {
      const half = (SIZES[c.type] ?? SIZES.car)[0] / 2 / U;
      put(c.id, c.type, c.x, c.y, this.carZ(c), c.headingScreenRad, c.rid, c.tunnel, c.bridge, () => this.roadS(c.rid, c.x, c.y), c.variant,
        c.siren ? 7 : 3, this.carRise(c, Math.cos(c.headingScreenRad), Math.sin(c.headingScreenRad), half));
    }
    const box: [number, number, number, number] = [this.area.x0 - 2000, this.area.y0 - 2000, this.area.x1 + 2000, this.area.y1 + 2000];
    for (const s of transitSections(this.transit, this.shapes, secOfDay, dayMask, box)) {
      const z = s.way >= 0 ? this.edgeZ(s.way, s.s) : 0;
      const e = this.data.edges[s.way];
      // a tram's or a train's lamps are at its two ends (a tram's last section is turned round: its front is the train's rear)
      const one = s.kind === "funicular", last = s.end === -1;
      const rise = s.way >= 0 ? this.edgeRise(s.way, s.s, (SIZES[s.type] ?? SIZES.tram_mid)[0] / 2 / U) * s.along : 0;
      put(1_000_000 + s.shape * 1000 + Math.round(s.d0) % 1000, s.type, s.x, s.y, z, s.h, s.way, e?.st === "tunnel", e?.st === "bridge", () => s.s, 0,
        one ? 3 : s.end === 1 ? 1 : last ? (s.kind === "tram" ? 0 : 2) : 0, rise);
    }
    // (last: there is room for 4,096, and a city seen from afar has more parked cars than that)
    for (const [i, c] of this.parked.entries()) {
      put(2_000_000 + i, c.variant % 7 === 0 ? "van" : "car", c.x, c.y, c.z, c.hs, -1, false, false, () => 0, c.variant, 0);
    }
    this.count = n;
    return n;
  }
}
