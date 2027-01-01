// The planes between two answers of the service, and as the picture takes them (v2/docs/specs/extras.md rule 10): each goes on as it was last heard to, and an answer
// that says otherwise is met over some seconds, not in a jump.
import type { Plane } from "./findel.ts";
import { FIELD_M } from "./findel.ts";
import type { ModelInfo } from "../vehicles.ts";
import type { VehicleInstances } from "../gl/compositor.ts";

type V3 = [number, number, number];
const RAD = Math.PI / 180, MEET_S = 3, GONE_S = 75, TURN_S = 25;
export interface Seen { e: number; n: number; z: number; /** degrees from north */ nose: number; climb: number; v: number }

/** Where a plane is `s` seconds after it was heard. */
export function onward(p: Plane, s: number): Seen {
  const w = p.turn * RAD, a = p.track * RAD, k = Math.min(s, TURN_S), rest = s - k, b = a + w * k;
  const [x, y] = Math.abs(w) < 1e-3 ? [Math.sin(a) * k, Math.cos(a) * k] : [(Math.cos(a) - Math.cos(b)) / w, (Math.sin(b) - Math.sin(a)) / w];
  const z = p.z + p.climb * s;
  return { e: p.e + p.v * (x + Math.sin(b) * rest), n: p.n + p.v * (y + Math.cos(b) * rest), z: p.climb < 0 ? Math.max(z, Math.min(p.z, FIELD_M)) : z, nose: p.nose + p.turn * k, climb: p.climb, v: p.v };
}

const LONG: [RegExp, string, number][] = [[/^B74/, "b748", 0.93], [/^B78|^B77|^B76|^A3[03459]|^A30|^MD11|^IL/, "wide", 1], [/^DH8|^AT[4-7]|^SF34|^F50/, "dh8d", 0.95],
  [/^E19|^E29|^E17|^E75|^BCS|^CRJ|^F100|^F70/, "e295", 0.93], [/^B73|^B3|^A3[12]|^A[12]\dN|^B75/, "b738", 1], [/^C[2567]|^GL|^FA|^F2|^F9|^LJ|^E[35]|^CL|^H25|^GA|^PC/, "e295", 0.5]];
/** The model of a plane and its size to it: Cargolux's and Luxair's own by their calls, else the shape most like its type, plain. */
export function look(name: string, type: string): [string, number] {
  const line = /^(CLX|ICV)/.test(name) ? "_cargolux" : /^LGL/.test(name) ? "_luxair" : "";
  const [, kind, size] = LONG.find(([r]) => r.test(type)) ?? [/./, "b738", 0.9];
  const exact = { B748: 1, B738: 1, B38M: 1, E295: 1, DH8D: 1, E190: 0.87, B737: 0.85, B744: 0.93 }[type] ?? size;
  return [`plane_${kind}${(kind === "b748" ? line === "_cargolux" : line === "_luxair" && kind !== "wide") ? line : ""}`, exact];
}

interface Flying { p: Plane; /** the page's time it was there at (ms) */ t0: number; /** how far off the picture was when this was heard (m, degrees), and when (ms) */ off: [number, number, number, number]; met: number }
export class Planes {
  private all = new Map<string, Flying>();
  private kinds = new Map<string, { i: number; size: number[] }>();
  count = 0;
  inst = new Float32Array(0); size = new Float32Array(0); tint = new Float32Array(0); tilt = new Float32Array(0); model = new Uint8Array(0); casts = new Float32Array(0);
  /** what is in the sky now, for the checks and the sound */
  now: (Seen & { id: string; name: string; kind: string })[] = [];
  constructor(models: ModelInfo[]) { models.forEach((m, i) => this.kinds.set(m.kind, { i, size: m.size })); }

  private where(f: Flying, t: number): Seen {
    const s = onward(f.p, (t - f.t0) / 1000), k = Math.exp(-(t - f.met) / 1000 / MEET_S);
    return { ...s, e: s.e + f.off[0] * k, n: s.n + f.off[1] * k, z: s.z + f.off[2] * k, nose: s.nose + f.off[3] * k };
  }
  take(planes: Plane[], t: number) {
    const told = new Set(planes.map((p) => p.id));
    for (const p of planes) {
      const old = this.all.get(p.id), f: Flying = { p, t0: t - p.age * 1000, off: [0, 0, 0, 0], met: t };
      if (old) {
        const a = this.where(old, t), b = onward(p, p.age), far = Math.hypot(a.e - b.e, a.n - b.n);
        if (far < 1500) f.off = [a.e - b.e, a.n - b.n, a.z - b.z, ((a.nose - b.nose + 540) % 360) - 180];
      }
      this.all.set(p.id, f);
    }
    for (const [id, f] of this.all) if (!told.has(id) && (t - f.t0) / 1000 > 30) this.all.delete(id);
  }
  /**
   * The planes as instances. The picture is without perspective: a thing moved along the look stays where it is on the screen. So a plane, higher than all the depth has room for,
   * is drawn at the near end of it (fwd: the way the camera looks; near: that depth, m), over everything, as it is. Its shadow's boxes are moved the same way along the sun's ray, down to
   * just over the highest ground: `casts`.
   */
  update(t: number, origin: [number, number], fwd: V3, near: number, sun: V3) {
    for (const [id, f] of this.all) if ((t - f.t0) / 1000 > GONE_S) this.all.delete(id);
    this.count = 0; this.now = [];
    if (this.inst.length < this.all.size * 4) {
      const n = this.all.size + 4;
      this.inst = new Float32Array(n * 4); this.size = new Float32Array(n * 4); this.tint = new Float32Array(n * 4); this.tilt = new Float32Array(n); this.model = new Uint8Array(n);
    }
    const casts: number[] = [];
    for (const { p, f } of [...this.all.values()].map((f) => ({ p: f.p, f }))) {
      const s = this.where(f, t), [kind, k] = look(p.name, p.type), m = this.kinds.get(kind);
      if (!m) continue;
      const i = this.count++, h = Math.PI / 2 - s.nose * RAD, P: V3 = [s.e - origin[0], s.n - origin[1], s.z + 4 * k];
      this.now.push({ ...s, id: p.id, name: p.name, kind });
      const slide = s.z - FIELD_M > 60 ? near - (P[0] * fwd[0] + P[1] * fwd[1] + P[2] * fwd[2]) : 0;
      this.inst.set([P[0] + fwd[0] * slide, P[1] + fwd[1] * slide, P[2] + fwd[2] * slide, h], i * 4);
      this.tint.set([1, 1, 1, k], i * 4);
      this.tilt[i] = p.v < 30 || s.z < FIELD_M + 5 ? 0 : Math.max(0, Math.min(0.25, p.climb / p.v + 0.07));
      this.model[i] = m.i;
      if (sun[2] < 0.06) continue;
      const down = Math.max(0, P[2] - 420) / sun[2], q = [P[0] - sun[0] * down, P[1] - sun[1] * down, P[2] - sun[2] * down], L = m.size[0] * k, W = m.size[1] * k, c = Math.cos(h), u = Math.sin(h);
      const box = (x: number, y: number, turn: number, l: number, w: number) => casts.push(q[0] + x * c - y * u, q[1] + x * u + y * c, q[2], h + turn, l, w, 1.5, 4);
      box(0, 0, 0, L * 0.94, L * 0.09); box(-L * 0.06, W * 0.25, 0.5, L * 0.13, W * 0.55); box(-L * 0.06, -W * 0.25, -0.5, L * 0.13, W * 0.55); box(-L * 0.45, 0, 0, L * 0.07, W * 0.34);
    }
    this.casts = new Float32Array(casts);
  }
  /** The planes and the vehicles together, as one list for the picture: the planes first, as the picture takes so many and no more (a whole city's traffic is more). */
  with(v: VehicleInstances | null): VehicleInstances | null {
    if (!this.count) return v;
    const n = v?.count ?? 0, c = this.count, N = n + c, join = (a: Float32Array | undefined, b: Float32Array, k: number) => { const o = new Float32Array(N * k); o.set(b.subarray(0, c * k)); if (a) o.set(a.subarray(0, n * k), c * k); return o; };
    const model = new Uint8Array(N), bytes = (a?: Uint8Array) => { const o = new Uint8Array(N); if (a) o.set(a.subarray(0, n), c); return o; };
    model.set(this.model.subarray(0, c));
    if (v?.model) model.set(v.model.subarray(0, n), c);
    return { count: N, inst: join(v?.inst, this.inst, 4), size: join(v?.size, this.size, 4), tint: join(v?.tint, this.tint, 4), tilt: join(v?.tilt, this.tilt, 1), model, deep: bytes(v?.deep), lamps: bytes(v?.lamps), casts: this.casts };
  }
}
