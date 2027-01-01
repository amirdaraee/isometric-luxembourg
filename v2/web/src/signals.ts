// The traffic lights' masts (v2/docs/specs/extras.md rule 11): each shows what the cars that come to its line obey (sim/traffic.ts lightOf).
import type { VehicleInstances } from "./gl/compositor.ts";
import type { ModelInfo } from "./vehicles.ts";

/** A line to wait at (E, N), the way those who come to it drive, and its mast (E, N, height). */
export type LightRow = [number, number, number, number, number, number, number];
export interface More { count: number; inst: Float32Array; size: Float32Array; tint: Float32Array; tilt: Float32Array; model: Uint8Array; casts?: Float32Array }

/** More things in the list of what moves: they first, as the picture takes so many and no more (a whole city's traffic is more). */
export function joined(m: More, v: VehicleInstances | null): VehicleInstances | null {
  if (!m.count) return v;
  const n = v?.count ?? 0, c = m.count, N = n + c;
  const join = (a: Float32Array | undefined, b: Float32Array, k: number) => { const o = new Float32Array(N * k); o.set(b.subarray(0, c * k)); if (a) o.set(a.subarray(0, n * k), c * k); return o; };
  const bytes = (a: Uint8Array | undefined, b?: Uint8Array) => { const o = new Uint8Array(N); if (b) o.set(b.subarray(0, c)); if (a) o.set(a.subarray(0, n), c); return o; };
  return { count: N, inst: join(v?.inst, m.inst, 4), size: join(v?.size, m.size, 4), tint: join(v?.tint, m.tint, 4), tilt: join(v?.tilt, m.tilt, 1), model: bytes(v?.model, m.model), deep: bytes(v?.deep), lamps: bytes(v?.lamps), casts: m.casts ?? v?.casts };
}

/** From which scale (screen pixels a map pixel) a mast is more than a dot. */
export const SIGNALS_FROM = 0.3;
const MOST = 400;

export class Signals implements More {
  count = 0;
  inst = new Float32Array(MOST * 4); size = new Float32Array(MOST * 4); tint = new Float32Array(MOST * 4).fill(1); tilt = new Float32Array(MOST); model = new Uint8Array(MOST);
  private rows: LightRow[]; private origin: [number, number]; private kinds: number[];
  constructor(rows: LightRow[], models: ModelInfo[], origin: [number, number]) {
    this.rows = rows; this.origin = origin; this.kinds = ["green", "amber", "red"].map((c) => models.findIndex((m) => m.kind === `signal_${c}`));
  }
  /** The lights as the traffic takes them: metres from the origin, y to the south. */
  forTraffic(): { x: number; y: number; tx: number; ty: number }[] { return this.rows.map(([e, n, u, v]) => ({ x: e - this.origin[0], y: this.origin[1] - n, tx: u, ty: -v })); }
  /** box: what is in view (m from the origin, y to the south); state: 0 green, 1 amber, 2 red for a light. */
  update(box: { x0: number; y0: number; x1: number; y1: number }, state: (i: number) => number) {
    this.count = 0;
    if (this.kinds.some((k) => k < 0)) return;
    for (let i = 0; i < this.rows.length && this.count < MOST; i++) {
      const [, , u, v, e, n, z] = this.rows[i], x = e - this.origin[0], y = n - this.origin[1];
      if (x < box.x0 || x > box.x1 || -y < box.y0 || -y > box.y1) continue;
      const k = this.count++;
      this.inst.set([x, y, z, Math.atan2(v, u)], k * 4);
      this.model[k] = this.kinds[state(i)];
    }
  }
}
