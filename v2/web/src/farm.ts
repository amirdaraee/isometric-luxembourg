// What works, lies and grazes on the fields (v2/docs/specs/extras.md rule 18): machines going up and down the rows in the weeks their work is done, bales after the harvest, cattle
// on the pastures. It is scenery, told by the field's number and the day; the same for everybody on that day.
import { bales, CROPS, grazing, work, type Crop } from "./crops.ts";
import type { VehicleInstances } from "./gl/compositor.ts";
import type { ModelInfo } from "./vehicles.ts";

export interface FarmInfo { crops: string[]; fields: [e: number, n: number, crop: number, phase: number, seed: number, passes: number[][]][] }
interface Field { crop: Crop; phase: number; seed: number; x: number; y: number; r: number; ways: Float32Array[]; long: number[] }
type Box = { x0: number; y0: number; x1: number; y1: number };

const MOST = 1600, BALE_EVERY_M = 38, TURN_S = 9;
const PACE = { combine: 1.7, forage: 1.8, baler: 2.4, plough: 2.1, drill: 2.3, mower: 3, sprayer: 2.6 } as const;       // metres a second
export const FARM_FROM = 0.3;              // screen pixels to a metre
const rnd = (a: number, b: number) => { const x = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return x - Math.floor(x); };

/** A place on a way, `s` metres along it: x, y, z, its heading. */
export function onWay(w: Float32Array, s: number, out: number[] = []): number[] {
  const n = w.length / 3;
  let i = 0, left = s;
  for (; i < n - 2; i++) { const L = Math.hypot(w[i * 3 + 3] - w[i * 3], w[i * 3 + 4] - w[i * 3 + 1]); if (left <= L) break; left -= L; }
  const dx = w[i * 3 + 3] - w[i * 3], dy = w[i * 3 + 4] - w[i * 3 + 1], L = Math.hypot(dx, dy) || 1, t = Math.min(1, Math.max(0, left / L));
  out[0] = w[i * 3] + dx * t; out[1] = w[i * 3 + 1] + dy * t; out[2] = w[i * 3 + 2] + (w[i * 3 + 5] - w[i * 3 + 2]) * t; out[3] = Math.atan2(dy, dx); out[4] = (w[i * 3 + 5] - w[i * 3 + 2]) / L;
  return out;
}

/** Where a machine is that goes up one way and down the next, and over them again back to where it began: `go` metres since then. */
export function upAndDown(f: Pick<Field, "ways" | "long">, go: number, pace: number): number[] {
  const turn = TURN_S * pace, n = f.ways.length, of = (k: number) => (k % (2 * n) < n ? k % (2 * n) : 2 * n - 1 - (k % (2 * n))), all = 2 * f.long.reduce((s, L) => s + L + turn, 0);
  let s = ((go % all) + all) % all, k = 0;
  while (s >= f.long[of(k)] + turn) s -= f.long[of(k++)] + turn;
  const back = k % 2 === 1, L = f.long[of(k)];
  if (s <= L) { const p = onWay(f.ways[of(k)], back ? L - s : s); if (back) { p[3] += Math.PI; p[4] = -p[4]; } return p; }
  // the turn at the end: to the next way's beginning in a bow
  const a = onWay(f.ways[of(k)], back ? 0 : L), m = of(k + 1), b = onWay(f.ways[m], back ? 0 : f.long[m]), t = (s - L) / turn, e = t * t * (3 - 2 * t);
  const h0 = a[3] + (back ? Math.PI : 0), h1 = b[3] + (back ? 0 : Math.PI);
  let d = h1 - h0; while (d > Math.PI) d -= 2 * Math.PI; while (d < -Math.PI) d += 2 * Math.PI;
  const out = Math.sin(t * Math.PI) * 4;
  return [a[0] + (b[0] - a[0]) * e + Math.cos(h0) * out, a[1] + (b[1] - a[1]) * e + Math.sin(h0) * out, a[2] + (b[2] - a[2]) * e, h0 + d * e, 0];
}

export class Farm {
  count = 0;
  readonly inst = new Float32Array(4 * MOST); readonly size = new Float32Array(4 * MOST); readonly tint = new Float32Array(4 * MOST);
  readonly model = new Uint8Array(MOST); readonly tilt = new Float32Array(MOST); readonly deep = new Uint8Array(MOST);
  fields: Field[] = [];
  /** what was put there last: kinds and how many (the checks read it) */
  put: Record<string, number> = {};
  private of = new Map<string, number>(); private sizes: number[][];

  constructor(info: FarmInfo, models: ModelInfo[], origin: [number, number]) {
    models.forEach((m, i) => this.of.set(m.kind, i)); this.sizes = models.map((m) => m.size);
    if (info.crops.join() !== CROPS.join()) throw new Error(`other crops than the page knows: ${info.crops}`);
    for (const [e, n, crop, phase, seed, passes] of info.fields) {
      if (!passes.length) continue;
      const ways = passes.map((p) => Float32Array.from(p, (v, i) => v / 10 + (i % 3 === 0 ? e - origin[0] : i % 3 === 1 ? n - origin[1] : 0)));
      const long = ways.map((w) => { let s = 0; for (let i = 3; i < w.length; i += 3) s += Math.hypot(w[i] - w[i - 3], w[i + 1] - w[i - 2]); return s; });
      let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
      for (const w of ways) for (let i = 0; i < w.length; i += 3) { x0 = Math.min(x0, w[i]); x1 = Math.max(x1, w[i]); y0 = Math.min(y0, w[i + 1]); y1 = Math.max(y1, w[i + 1]); }
      this.fields.push({ crop: CROPS[crop], phase, seed: seed + ((e * 7 + n * 13) % 9973), x: (x0 + x1) / 2, y: (y0 + y1) / 2, r: Math.hypot(x1 - x0, y1 - y0) / 2 + 15, ways, long });
    }
  }

  private add(kind: string, p: number[], scale = 1) {
    const m = this.of.get(kind), i = this.count;
    if (m === undefined || i >= MOST) return;
    this.inst[i * 4] = p[0]; this.inst[i * 4 + 1] = p[1]; this.inst[i * 4 + 2] = p[2] + 0.12;      // (on the stubble, not in it)
    this.inst[i * 4 + 3] = p[3];
    this.size.set([this.sizes[m][0] * scale, this.sizes[m][1] * scale, this.sizes[m][2] * scale, 0], i * 4); this.tint.set([1, 1, 1, scale], i * 4);
    this.model[i] = m; this.tilt[i] = p[4] ?? 0; this.count++; this.put[kind] = (this.put[kind] ?? 0) + 1;
  }

  /** Those in a box of the ground on a day of the year, at a second of that day. calm: false in rain or on snow (only the cattle stay). */
  update(box: Box, day: number, seconds: number, calm: boolean) {
    this.count = 0; this.put = {};
    const D = Math.floor(day), hour = seconds / 3600;
    for (const f of this.fields) {
      if (f.x + f.r < box.x0 || f.x - f.r > box.x1 || f.y + f.r < box.y0 || f.y - f.r > box.y1) continue;
      const w = work(f.crop, f.phase, D + 0.5), late = w === "combine" || w === "baler" ? 21.5 : 18.5;
      if (w && calm && hour >= 8 && hour < late && rnd(f.seed, D) < 0.75) this.add(`farm_${w}`, upAndDown(f, seconds * PACE[w] + f.seed * 31, PACE[w]));
      const lie = bales(f.crop, f.phase, D + 0.5);
      if (lie) f.ways.forEach((way, k) => {
        for (let s = BALE_EVERY_M * (0.3 + 0.6 * rnd(f.seed, k)), i = 0; s < f.long[k] - 4; s += BALE_EVERY_M * (0.8 + 0.4 * rnd(f.seed + i, k)), i++) {
          const p = onWay(way, s), off = (rnd(f.seed + i * 3, k + 7) - 0.5) * 3;
          p[0] -= Math.sin(p[3]) * off; p[1] += Math.cos(p[3]) * off; p[3] += (rnd(f.seed, i + k * 9) - 0.5) * 1.2 + Math.PI / 2; p[4] = 0;
          this.add(lie === 2 ? "farm_bale_wrapped" : "farm_bale", p);
        }
      });
      if (grazing(f.crop, D) && rnd(f.seed, 3) < 0.7) {
        // a herd: round one place, each beast stepping on now and then
        const n = 6 + Math.floor(rnd(f.seed, 5) * 16), k0 = Math.floor(rnd(f.seed, 11 + D % 5) * f.ways.length);
        const herd = this.count;
        for (let i = 0; i < n; i++) {
          const k = Math.min(f.ways.length - 1, Math.max(0, k0 + Math.round((rnd(f.seed, 20 + i) - 0.5) * 3))), L = f.long[k];
          const t = seconds / 240 + rnd(f.seed, 60 + i) * 50, step = Math.floor(t), part = Math.min(1, (t - step) * 12), at = (q: number) => rnd(f.seed + i * 17, q % 97);
          const mid = L * (0.25 + 0.5 * rnd(f.seed, 9)), s = mid + (at(step) + (at(step + 1) - at(step)) * part - 0.5) * Math.min(L * 0.45, 80);
          const p = onWay(f.ways[k], Math.min(L - 1, Math.max(1, s))), off = (rnd(f.seed, 90 + i) - 0.5) * 9;
          p[0] -= Math.sin(p[3]) * off; p[1] += Math.cos(p[3]) * off;
          p[3] = part < 1 ? p[3] + (at(step + 1) < at(step) ? Math.PI : 0) : rnd(f.seed + i, step) * 6.283; p[4] = 0;
          let free = true;
          for (let j = herd; j < this.count; j++) if (Math.hypot(this.inst[j * 4] - p[0], this.inst[j * 4 + 1] - p[1]) < 3.4) { free = false; break; }
          if (free) this.add(rnd(f.seed, 30) < 0.55 ? "farm_cow" : "farm_cow_brown", p, 0.9 + 0.2 * rnd(f.seed, 120 + i));
        }
      }
    }
  }
}
export type { VehicleInstances };
