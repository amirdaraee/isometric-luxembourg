// Which aircraft are Findel's, and how often to ask (v2/docs/specs/extras.md rule 10). No page and no server in it: the service (Sky) and the tests use it.

/** An aircraft as the open feed tells of it (adsb.lol, readsb's names): feet, knots, degrees, feet a minute. */
export interface Heard { hex: string; flight?: string; t?: string; category?: string; lat?: number; lon?: number; alt_baro?: number | "ground"; alt_geom?: number; nav_qnh?: number;
  gs?: number; track?: number; true_heading?: number; track_rate?: number; baro_rate?: number; geom_rate?: number; seen_pos?: number }
/** ... and as the page is told of it: metres (EPSG:2169, height over the sea), metres a second, degrees from north. age: seconds since it was there. */
export interface Plane { id: string; name: string; type: string; way: "in" | "out"; e: number; n: number; z: number; v: number; track: number; nose: number; turn: number; climb: number; age: number }
export interface Reply { planes: Plane[]; /** ask again in so many seconds */ next: number }

const FT = 0.3048, KT = 0.514444, FIELD: [number, number] = [82913, 76855];
/** The field's height (m), and how much lower the sea is than the ellipsoid the satellites measure from, here (m). */
export const FIELD_M = 376, GEOID_M = 47.5;
const RANGE_M = 32_000;

const E = [78690.441, 25.455, 72259.776, 0.195, -1478.756, 0.028, -0.001, -11.102, 0.006, -0.585], N = [76153.575, 111222.515, -16.538, 9.613, 0.088, 480.343, -0.017, 0.01, -2.701, -0.001];
/** Latitude and longitude as metres of EPSG:2169: a fit to PROJ's own, within 2 cm for 50 km round the city. */
export function metres(lat: number, lon: number): [number, number] {
  const a = lat - 49.62, b = lon - 6.15, t = [1, a, b, a * a, a * b, b * b, a * a * a, a * a * b, a * b * b, b * b * b];
  return [E.reduce((s, k, i) => s + k * t[i], 0), N.reduce((s, k, i) => s + k * t[i], 0)];
}

/** What an aircraft is to Findel: landing there, leaving it, or null (it passes over, stands, is too small, or is not told of well enough). `known`: what it was before; it stays that while it is near. */
export function ofFindel(a: Heard, known?: "in" | "out"): Plane | null {
  if (a.lat === undefined || a.lon === undefined || a.gs === undefined || (a.track ?? a.true_heading) === undefined || (a.seen_pos ?? 0) > 30) return null;
  if (!/^A[2-5]$/.test(a.category ?? "")) return null;                                  // gliders, light aircraft, helicopters, cars on the field
  const [e, n] = metres(a.lat, a.lon), v = a.gs * KT, dx = FIELD[0] - e, dy = FIELD[1] - n, d = Math.hypot(dx, dy);
  const ground = a.alt_baro === "ground";
  if (d > RANGE_M || (ground && v < 15)) return null;
  const z = ground ? FIELD_M : a.alt_geom !== undefined ? a.alt_geom * FT - GEOID_M : typeof a.alt_baro === "number" ? a.alt_baro * FT + ((a.nav_qnh ?? 1013.25) - 1013.25) * 8.3 : NaN;
  if (!Number.isFinite(z)) return null;
  const climb = ground ? 0 : (a.geom_rate ?? a.baro_rate ?? 0) * FT / 60, h = z - FIELD_M, track = (a.track ?? a.true_heading)!, th = track * Math.PI / 180;
  const towards = d < 1 ? 1 : (Math.sin(th) * dx + Math.cos(th) * dy) / d;
  let way: "in" | "out" | null = known ?? null;
  if (climb > 1.5 && h < 300 + 0.16 * d && (towards < 0.2 || d < 4000)) way = "out";
  else if (way === null && climb < 1.5 && h < 400 + 0.075 * d && (towards > 0.2 || (h < 1400 && d < 25_000))) way = "in";
  if (!way || h > 400 + 0.2 * d) return null;
  return { id: a.hex, name: (a.flight ?? "").trim(), type: a.t ?? "", way, e: Math.round(e * 10) / 10, n: Math.round(n * 10) / 10, z: Math.round(Math.max(z, FIELD_M - 160) * 10) / 10, v: Math.round(v * 10) / 10,
    track, nose: a.true_heading ?? track, turn: Math.max(-4, Math.min(4, a.track_rate ?? 0)), climb: Math.round(climb * 100) / 100, age: a.seen_pos ?? 0 };
}

/** Seconds until the feed is asked again: ten while a plane lands or leaves, a minute under an empty sky; slower where what is left of the day's questions would not last. */
export function wait(busy: boolean, left: number, reset: number): number {
  if (left <= 2) return Math.max(60, reset);
  const even = reset / left;                                                                    // as if somebody looked all day
  return Math.ceil(busy ? Math.max(10, even / 12) : Math.max(60, even / 2));
}

/** The service: asks the feed at most when `wait` says so and only when it is asked itself; all who look share one answer. */
export class Sky {
  private at = 0; private next = 0; private planes: Plane[] = []; private asking: Promise<void> | null = null; private was = new Map<string, "in" | "out">(); private ask: () => Promise<Response>; private clock: () => number;
  constructor(ask: () => Promise<Response>, clock: () => number = Date.now) { this.ask = ask; this.clock = clock; }
  /** Called with what it knows after each question; `load` takes it back (a service that is put away while nobody looks: v2/planes/worker.ts). */
  keep: (s: string) => void = () => {};
  load(s: string) { const o = JSON.parse(s) as { at: number; next: number; planes: Plane[] }; this.at = o.at; this.next = o.next; this.planes = o.planes; this.was = new Map(o.planes.map((p) => [p.id, p.way])); }
  async now(): Promise<Reply> {
    if (this.clock() >= this.next) await (this.asking ??= this.fetch().finally(() => { this.asking = null; }));
    const t = this.clock(), old = (t - this.at) / 1000;
    return { planes: old > 90 ? [] : this.planes.map((p) => ({ ...p, age: Math.round((p.age + old) * 10) / 10 })), next: Math.max(2, Math.ceil((this.next - t) / 1000)) };
  }
  private async fetch() {
    let pause = 60;
    try {
      const r = await this.ask(), num = (k: string, d: number) => { const v = r.headers.get(k); return v === null || !Number.isFinite(+v) ? d : +v; };
      const left = num("x-ratelimit-remaining", 400), reset = num("x-ratelimit-reset", 86400);
      if (!r.ok) pause = r.status === 429 ? Math.max(120, Math.min(reset, 3600)) : 120;
      else {
        const got = ((await r.json()) as { ac?: Heard[] }).ac ?? [], was = this.was;
        this.planes = got.map((a) => ofFindel(a, was.get(a.hex))).filter((p): p is Plane => !!p);
        this.was = new Map(this.planes.map((p) => [p.id, p.way]));
        this.at = this.clock();
        pause = wait(this.planes.length > 0, left, reset);
      }
    } catch { /* no answer: what was heard stays until it is too old, and the feed is let alone for a minute */ }
    this.next = this.clock() + pause * 1000;
    this.keep(JSON.stringify({ at: this.at, next: this.next, planes: this.planes }));
  }
}
/** What the service asks: all within 20 nautical miles of the field. */
export const FEED = "https://api.adsb.lol/v2/lat/49.6266/lon/6.2115/dist/20";
