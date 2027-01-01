// Cars standing in the car parks (v2/docs/specs/extras.md rule 17): which of them are there at an hour, and those round the view as the compositor takes them.
import type { ModelInfo } from "./vehicles.ts";

export interface ParkedInfo { sets: { at: [number, number, number]; n: number; file: string }[]; paint: [number, number, number][] }
type Box = { x0: number; y0: number; x1: number; y1: number };

const CELL_M = 128, ROW = 12;
/** Cars are drawn from this many screen pixels to a metre on, and throw shadows from the second on. */
export const PARKED_FROM = 0.45, PARKED_SHADOWS_FROM = 1.6;
const MOST_SHADOWS = 1500;

/** The share of a car park's bays taken, by what it is for: homes, work and shops, mixed, the airport. In sixteenths: what is drawn changes only so often. */
export function taken(use: number, hour: number, restDay: boolean): number {
  const ramp = (a: number, b: number) => { const t = Math.min(1, Math.max(0, (hour - a) / (b - a))); return t * t * (3 - 2 * t); };
  const day = ramp(6.5, 9.5) * (1 - ramp(16.5, 20));
  const s = use === 0 ? 0.78 - (restDay ? 0.16 : 0.44) * day : use === 1 ? 0.07 + (restDay ? 0.26 : 0.75) * day : use === 2 ? 0.3 + 0.3 * day : 0.82;
  return Math.round(s * 16) / 16;
}

/** All of them, in squares of the ground. Places are local: metres from `origin`. */
export class Parked {
  n = 0;
  /** of the last `near`: instances of eight floats (E, N, z, way, r, g, b, scale), and their boxes' shadows (CAST_FS) */
  inst = new Float32Array(0); count = 0;
  casts = new Float32Array(0);
  /** what is standing, for the kept shadows */
  key = "";
  readonly model: number;
  private cells = new Map<string, { x: number; y: number; rows: number[] }>();
  private all: Float32Array;
  private use: Uint8Array; private turn: Uint8Array;
  private was = ""; private size: number[];

  constructor(info: ParkedInfo, bytes: ArrayBuffer[], models: ModelInfo[], origin: [number, number]) {
    this.model = models.findIndex((m) => m.kind === "parked_car");
    this.size = models[this.model]?.size ?? [4.4, 1.85, 1.45];
    const n = info.sets.reduce((s, q) => s + q.n, 0);
    this.all = new Float32Array(n * 8); this.use = new Uint8Array(n); this.turn = new Uint8Array(n);
    info.sets.forEach((set, k) => {
      const d = new DataView(bytes[k]);
      if (d.byteLength !== set.n * ROW) throw new Error(`${set.file}: ${d.byteLength} bytes for ${set.n} cars`);
      for (let i = 0; i < set.n; i++) {
        const e = d.getUint32(i * ROW, true), kind = d.getUint8(i * ROW + 11), j = this.n++;
        const x = set.at[0] - origin[0] + (e & 0xffffff) / 10, y = set.at[1] - origin[1] + d.getUint32(i * ROW + 4, true) / 10;
        this.all.set([x, y, set.at[2] + d.getUint16(i * ROW + 8, true) / 50, d.getUint8(i * ROW + 10) / 128 * Math.PI, ...(info.paint[kind & 15] ?? [1, 1, 1]), 1], j * 8);
        this.use[j] = kind >> 4; this.turn[j] = e >>> 24;
        const cx = Math.floor(x / CELL_M), cy = Math.floor(y / CELL_M), at = `${cx} ${cy}`;
        let c = this.cells.get(at);
        if (!c) this.cells.set(at, c = { x: cx * CELL_M, y: cy * CELL_M, rows: [] });
        c.rows.push(j);
      }
    });
  }

  /** Takes those in and round a box of the ground; true where they are others than before. */
  near(box: Box, hour: number, restDay: boolean, shadows: boolean): boolean {
    const share = [0, 1, 2, 3].map((u) => taken(u, hour, restDay) * 256);
    const cells = [...this.cells.entries()].filter(([, c]) => c.x + CELL_M > box.x0 && c.x < box.x1 && c.y + CELL_M > box.y0 && c.y < box.y1);
    const was = `${share} ${shadows} ${cells.map(([k]) => k)}`;
    if (was === this.was) return false;
    this.was = was; this.key = `parked ${share}`;
    const most = cells.reduce((s, [, c]) => s + c.rows.length, 0);
    if (this.inst.length < most * 8) this.inst = new Float32Array(most * 8);
    this.count = 0;
    for (const [, c] of cells) for (const j of c.rows) if (this.turn[j] < share[this.use[j]]) this.inst.set(this.all.subarray(j * 8, j * 8 + 8), this.count++ * 8);
    const n = shadows ? Math.min(this.count, MOST_SHADOWS) : 0;
    this.casts = new Float32Array(n * 8);
    for (let i = 0; i < n; i++) {
      this.casts.set(this.inst.subarray(i * 8, i * 8 + 4), i * 8);
      this.casts.set([this.size[0], this.size[1], this.size[2], 2], i * 8 + 4);
    }
    return true;
  }
}
