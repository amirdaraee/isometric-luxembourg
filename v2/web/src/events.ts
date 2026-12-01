// Layer 13: the events of a day and their objects (v2/layers/events.py made the release's events.json). An event is
// on by its rule (calendar.ts) on the map's day, or because it was picked. Its objects are models standing on the
// ground: the compositor draws them into the same buffers as the tiles.

import { ruleOn, type Day } from "./calendar.ts";
import type { ModelInfo } from "./vehicles.ts";

export interface EventInfo {
  id: string; name: string; rule: string; season: string | null; hour: number | null; note: string;
  places: { name: string; e: number; n: number; objects: number }[];
  /** [model, e, n, z, heading (radians from east), colour (an index into the model's colours, -1: its own), scale] */
  objects: number[][];
  /** What flares and moves (v2/layers/events.py), drawn as points of light: lights in the trees round its places;
   * a procession's torches along a way (a point every 2 m), the first setting out at from_hour and one every
   * every_m after it for so many minutes, at speed_m_s; fireworks over a place, from from_hour for so many minutes, bursting
   * burst_m (least, most) over it. Colours 0..255. */
  sparks?: { at: number[][]; rgb: number[] };
  torches?: { route: number[][]; rgb: number[]; from_hour: number; minutes: number; every_m: number; length_m: number; speed_m_s: number };
  fireworks?: { e: number; n: number; z: number; rgb: number[][]; from_hour: number; minutes: number; burst_m: [number, number] };
}

export const SPARK_FLOATS = 8;
const h1 = (a: number, b: number) => { const s = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return s - Math.floor(s); };

/** Has any of the events something that moves (the frame has to be drawn again and again while it does)? */
export function eventsMove(on: EventInfo[], sec: number): boolean {
  return on.some((e) => (e.torches && within(e.torches, sec, e.torches.route.length * 2 / e.torches.speed_m_s)) || (e.fireworks && within(e.fireworks, sec, 6)));
}
function within(w: { from_hour: number; minutes: number }, sec: number, tail = 0): boolean {
  const t = sec - w.from_hour * 3600;
  return t >= 0 && t <= w.minutes * 60 + tail;
}

/**
 * The points of light of the events at `sec` (seconds of the day, with its fraction): eight floats each, local E,
 * N, z, size (m); r, g, b (0..1), strength (a flame's or a firework's is its strength and 2: SPARK_FS shows it by
 * day too). Lights in trees hang still and twinkle a little. Torches walk their
 * way one behind the other and flicker. A firework: every 1.7 s a shell goes up for 2.2 s to a height of its
 * own and bursts into 56 sparks that fly out, slow, sink and fade over 3.3 s. All of it is the same at the same
 * second (no random numbers but hashes of the shell's and the spark's numbers).
 */
export function eventSparks(on: EventInfo[], sec: number, origin: [number, number], out: Float32Array): number {
  let n = 0;
  const put = (e: number, nn: number, z: number, size: number, c: number[], a: number) => {
    if ((n + 1) * SPARK_FLOATS > out.length) return;
    out.set([e - origin[0], nn - origin[1], z, size, c[0] / 255, c[1] / 255, c[2] / 255, a], n * SPARK_FLOATS); n++;
  };
  for (const ev of on) {
    if (ev.sparks) ev.sparks.at.forEach((p, i) => put(p[0], p[1], p[2], 0.28, ev.sparks!.rgb, 0.75 + 0.25 * h1(i, Math.floor(sec * 1.5 + i * 0.37))));
    const T = ev.torches;
    if (T && within(T, sec, T.route.length * 2 / T.speed_m_s)) {
      const head = (sec - T.from_hour * 3600) * T.speed_m_s, R = T.route, L = (R.length - 1) * 2;
      // a torch sets out every every_m of the way walked, until the procession's time is up
      const last = Math.floor(Math.min(head, T.minutes * 60 * T.speed_m_s) / T.every_m);
      for (let i = Math.max(0, Math.ceil((head - L) / T.every_m)); i <= last; i++) {
        const s = head - i * T.every_m;
        if (s < 0 || s > L) continue;
        const k = Math.min(Math.floor(s / 2), R.length - 2), f = s / 2 - k, a = R[k], b = R[k + 1];
        const side = (h1(i, 7) - 0.5) * 2.4;                      // they walk four or five abreast
        const dx = b[0] - a[0], dy = b[1] - a[1], dl = Math.hypot(dx, dy) || 1;
        put(a[0] + dx * f - (dy / dl) * side, a[1] + dy * f + (dx / dl) * side, a[2] + (b[2] - a[2]) * f, 0.5, T.rgb, 2 + 0.65 + 0.35 * h1(i, Math.floor(sec * 9)));
      }
    }
    const F = ev.fireworks;
    if (F && within(F, sec, 6)) {
      const t = sec - F.from_hour * 3600, every = 1.7, rise = 2.2, life = 3.3;
      for (let k = Math.max(0, Math.floor((t - rise - life) / every)); k * every <= Math.min(t, F.minutes * 60); k++) {
        const age = t - k * every;
        if (age < 0 || age > rise + life) continue;
        const bx = F.e + (h1(k, 1) - 0.5) * 90, by = F.n + (h1(k, 2) - 0.5) * 90;
        const bz = F.z + F.burst_m[0] + (F.burst_m[1] - F.burst_m[0]) * h1(k, 3), col = F.rgb[Math.floor(h1(k, 4) * F.rgb.length) % F.rgb.length];
        if (age < rise) { const u = age / rise; put(bx, by, F.z + (bz - F.z) * (1 - (1 - u) * (1 - u)), 0.9, F.rgb[0], 2.7); continue; }
        const a = age - rise, r = (28 + 16 * h1(k, 5)) * (1 - Math.exp(-1.7 * a)), fade = Math.max(0, 1 - a / life);
        for (let j = 0; j < 56; j++) {
          const cz = 2 * h1(k * 61 + j, 11) - 1, az = 2 * Math.PI * h1(k * 61 + j, 12), cr = Math.sqrt(1 - cz * cz);
          put(bx + r * cr * Math.cos(az), by + r * cr * Math.sin(az), bz + r * cz - 2.4 * a * a, 1.5, col, 2 + fade * (0.6 + 0.4 * h1(j, Math.floor(sec * 12))));
        }
      }
    }
  }
  return n;
}

/** The events on: the picked one alone, or those whose rule holds that day. */
export function eventsOn(events: EventInfo[], d: Day, picked: string | null): EventInfo[] {
  if (picked) return events.filter((e) => e.id === picked);
  return events.filter((e) => ruleOn(e.rule, d));
}

/** The objects of those events as the compositor takes them: eight floats an instance (local E, N, z, heading;
 * r, g, b, scale) in runs of one model, and a key that says what stands (the kept shadows fall on them). */
export function instances(on: EventInfo[], models: ModelInfo[], origin: [number, number]):
  { inst: Float32Array; runs: [number, number, number][]; key: string } {
  const rows = on.flatMap((e) => e.objects).filter((o) => o[0] >= 0 && o[0] < models.length).sort((a, b) => a[0] - b[0]);
  const inst = new Float32Array(rows.length * 8);
  const runs: [number, number, number][] = [];
  rows.forEach((o, i) => {
    const [m, e, n, z, h, col, scale] = o;
    const c = col >= 0 ? models[m].colours[col % Math.max(models[m].colours.length, 1)] : null;
    inst.set([e - origin[0], n - origin[1], z, h, c ? c[0] / 255 : 1, c ? c[1] / 255 : 1, c ? c[2] / 255 : 1, scale || 1], i * 8);
    const last = runs[runs.length - 1];
    if (last && last[0] === m) last[2]++; else runs.push([m, i, 1]);
  });
  return { inst, runs, key: on.map((e) => e.id).join(",") };
}
