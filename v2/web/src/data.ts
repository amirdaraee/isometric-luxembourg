// Loading the release: index.json, tiles and data files. Data tiles (g.bin, k.bin, i.bin, h.bin) are rows of bytes
// delta-coded per byte and zlib-compressed (v2/layers/common.py pack_bin): decoded exactly with DecompressionStream.

import type { LightsConfig } from "./lights.ts";
import type { CutawaysIndex } from "./cutaways.ts";
import { limiter, retry, type Rank } from "./loadq.ts";
import { shape, type Shape } from "./three/unblock.ts";

/** from_zoom, k_step: the merged set's (far): the zoom it is made from, and its class byte = layer x k_step + class
 *  (releases before it covered every zoom: 16, the classes over 15 cut down). */
export interface LayerIndex { levels: number; tiles: Record<string, Record<string, number>>; files: string[]; from_zoom?: number; k_step?: number }
export interface ReleaseIndex {
  area: string;
  /** the files kept deflated beside themselves (<name>.z) */
  packed?: string[];
  /** heading: the camera's (heading.ts; releases before it and heading 0: none) */
  camera: { origin_en: [number, number]; elevation_deg: number; mpp: number; frame: { sx0: number; sy1: number };
    v1_offset_px: [number, number]; heading?: number };
  tile_px: number;
  /** Art pixels per map pixel along each axis (1 the draft, 2 the fine build; releases before it: 1). Every place
   *  in the viewer (the view, labels, the address) is in map pixels; only the tiles are finer. */
  detail?: number;
  levels: number;
  layers: Record<string, LayerIndex>;
  depth_cm: [number, number];
  extent_px: [number, number, number, number];
  light: { page?: number; e0: number; n0: number; step: number; width: number; height: number; zbase: number;
    encoding: { building_unit_m: number; tree_unit_m: number; structure_unit_m: number; cover_steps?: number } };
  /** The water's flow (v2/layers/flow.py): a grid of `step` metres from (e0, n0), in `file` (four bytes a cell). */
  flow?: { e0: number; n0: number; step: number; width: number; height: number; file: string };
  /** lamp_floats: the numbers a lamp in lamps.bin (5: E, N, ground z, heading, kind; before: 3, a point of light);
   * lamp_kinds: the kinds' models. */
  night: { grid?: { side: number; pages: string[]; m?: number }; windows: number; lamps: number; lamp_floats?: number; lamp_kinds?: string[] };
  config: LightConfig;
  palette: Record<string, Record<string, { rgb: [number, number, number] }>>;
  polygon_en: [number, number][];
  /** Tunnel view: the tubes' file and their depth range (releases built before it have none). */
  tunnels?: { file: string; tubes: number; casemates: number; depth_cm: [number, number] };
  /** The landmarks' boxes (infobox.ts): their info file, and how many it has. */
  info?: { file: string; landmarks: number };
  /** Landmark cutaways: their tiles under cutaways/<name>/ (releases built before them have none). */
  cutaways?: CutawaysIndex;
  /** The models of the vehicles and of the events' objects: their list and their mesh (releases before them: none,
   *  and vehicles are boxes). */
  models?: { file: string; mesh: string };
  /** The events of the area and where their objects stand (releases before them: none). */
  events?: { file: string };
}
/** Map pixels per pixel of a tile at zoom z: 2^z over the release's detail (zoom 0 of a fine build is half a map
 *  pixel per tile pixel). A tile at zoom z covers 512 times this. */
export function levelScale(idx: { detail?: number }, z: number): number {
  return 2 ** z / (idx.detail ?? 1);
}

export interface LightConfig {
  march: { t0_m: number; growth: number; steps: number; bias_m: number; normal_m?: number; refine?: number; min_cast_el_deg?: number;
    /** The shadows of the vehicles and of an event's objects (CAST_FS): the longest drawn (m along the ground), the
     * sun's elevation under which none is drawn, and the models that cast a cone's shadow. */
    cast?: { reach_m: number; min_el_deg: number; cones: string[] } };
  /** what moves (a vehicle): its shadow's share of a standing thing's, its length in its own heights, and from
   * which share of that length it fades */
  moving?: { shadow_share: number; shadow_reach_h: number; shadow_fade: number };
  /** a thing of rods and air (a big wheel, a crane's mast): its shadow's share of a solid thing's */
  airy?: { shadow_share: number };
  /** weather.ts: fog fills the valleys first (thick below fog_low_m, thin above fog_high_m); its grey by day and by night */
  weather?: { fog_low_m: number; fog_high_m: number; fog_day: number; fog_night: number };
  sun: { wrap: number; ambient: number; direct: number; shade: number[]; wall_shade: number[];
    toon: { bands: number[]; mid: number; floor: number; pale: number; ground_edge?: number; ground_lying?: [number, number] } };
  grade: { low_deg?: [number, number]; low_share?: number; golden_deg: [number, number]; golden_full_deg: number; blue_deg: [number, number]; night_deg: number;
    day_tint: number[]; golden_tint: number[]; golden_sun_gain: number; golden_amb_tint: number[]; golden_amb_gain: number;
    golden_shadow_soft: number; golden_fill: number; golden_fill_tint: number[]; golden_fill_el_deg: number; shadow_soft_m: [number, number]; blue_tint: number[]; blue_level: number;
    night_tint: number[]; night_level: number; night_desaturate: number; moon_az_el_deg: [number, number];
    moon_tint: number[]; moon_direct: number; moon_shadow: number };
  night: {
    /** The light of lamps on what is round them (LIGHTS_VS): how far it reaches (m), its colour and strength, for a
     * street lamp, a vehicle's headlamps (a cone of head_cone_deg either side, from head_height_m), its tail lamps
     * and a blue lamp; from which sun elevation down to which it comes on (dusk_deg: fully on, off); and how a
     * cartoon's light falls off (bands steps, banded: the share of it that is stepped). */
    lights?: LightsConfig;
    window_lit_share_evening: number; window_lit_share_late: number; lamp_height_m: number; lamp_radius_px: number;
    depth_eps_m: number; window_gain: number; window_halo: number; window_halo_grow: number; lamp_gain: number;
    church_glow?: number; church_warm?: number };
  /** Moving water (the light pass's waterLook): the fastest water's speed (m/s), the seconds a streak lives, a
   * streak's length and width (m), how much lighter and darker the streaks are, white water's strength, the share
   * of the streaks that shows on still water, and the pixel sizes (m) from which and at which they are gone. */
  water?: { speed_m_s: number; streak_s: number; streak_m: [number, number]; light: number; dark: number; white: number; still: number;
    gone_px_m: [number, number] };
  /** The sky's light on a cutaway's opening: its level by day, at golden hour and at night (releases before it: none). */
  cutaway?: { sky_day: number; sky_golden: number; sky_night: number };
  seasons: Record<string, { tree: number[]; green: number[]; sat: number }> & { snow_cos: number; snow_on_models?: number; snow_on_ways?: number };
  look: { sat_max: number; lum_min: number; lum_max: number; ink_depth_m: number; ink_normal_cos: number; ink_wide_scale: number[];
    /** a leafless tree's outline: this share of the limb's own colour (none: the ink's) */
    limb_ink?: number };
  vehicles: Record<string, number | number[]> & { depth_eps_m: number };
  xray?: { opacity: number; depth_step_m: number; depth_steps: number; deep_share: number; ink_px: number; axis_px: number;
    axis_min_px: number; vehicle_side: number };
}

/** The page is the three.js viewer (three.html: <html data-base="/world/">), whose release is the world's. */
export const WORLD = typeof document !== "undefined" && document.documentElement.dataset.base !== undefined;
export const BASE = (typeof location !== "undefined" && new URLSearchParams(location.search).get("data"))
  || (WORLD ? document.documentElement.dataset.base! : "/data/");

// Every file of the release is loaded through one queue (loadq.ts): at most LOADS at a time, a request the network
// fails made again. `wanted` (tiles) is asked when the load's turn comes: false drops it (rejected with Stale).
// `rank`: of the loads waiting, the highest runs first (a tile's is its zoom, so the coarse come first).
const LOADS = 32;
const load = limiter(LOADS);
// The release of the camera's heading (heading.ts): heading 0's at BASE, another's beside it in h<heading>/, each a
// whole release. A turn changes it; a load already asked for keeps its own.
let dir = "";
export function setHeadingDir(h: number) { dir = h ? `h${h}/` : ""; }
export function headingUrl(h: number, name: string) { return BASE + (h ? `h${h}/` : "") + name; }
function get<T>(name: string, read: (r: Response) => Promise<T>, wanted?: () => boolean, rank: Rank = 0): Promise<T> {
  const url = BASE + dir + name;
  return load(async () => read(await retry(() => fetch(url))), wanted, rank);
}

// The files the release keeps deflated beside themselves (index.json "packed": <name>.z), read as such.
let packed = new Set<string>();
export function setPacked(names: string[] | undefined) { packed = new Set(names ?? []); }

export function fetchJSON<T>(name: string, rank = 0): Promise<T> {
  if (packed.has(name)) return fetchBytes(name, rank).then((b) => JSON.parse(new TextDecoder().decode(b)) as T);
  return get(name, (r) => {
    if (!r.ok) throw new Error(`${name}: ${r.status}`);
    return r.json() as Promise<T>;
  }, undefined, rank);
}

/** The world's index, deflated where it is (v2/three/light_files.py): a city's has 7 MB. */
export async function fetchIndex<T>(): Promise<T> {
  return await fetchDeflated<T>("index.json").catch(() => null) ?? fetchJSON<T>("index.json");
}
/** A file that is there deflated only (<name>.z), past the queue: the map waits for it. */
export async function fetchDeflated<T>(name: string): Promise<T> {
  const r = await retry(() => fetch(`${BASE}${dir}${name}.z`));
  if (!r.ok) throw new Error(`${name}: ${r.status}`);
  return JSON.parse(new TextDecoder().decode(await inflate(await r.arrayBuffer()))) as T;
}

export function fetchBytes(name: string, rank = 0): Promise<ArrayBuffer> {
  const z = packed.has(name);
  return get(z ? name + ".z" : name, async (r) => {
    if (!r.ok) throw new Error(`${name}: ${r.status}`);
    if (!z) return r.arrayBuffer();
    const u = await inflate(await r.arrayBuffer());
    return u.buffer.slice(u.byteOffset, u.byteOffset + u.byteLength) as ArrayBuffer;
  }, undefined, rank);
}

import { undelta } from "./delta.ts";
export { undelta };

export async function inflate(buf: ArrayBuffer): Promise<Uint8Array> {
  const ds = new DecompressionStream("deflate");
  const out = new Response(new Blob([buf]).stream().pipeThrough(ds));
  return new Uint8Array(await out.arrayBuffer());
}

// A few workers unpack the data tiles (unpack.worker.ts); where there are none (the tests), the page does.
const POOL = typeof Worker === "undefined" ? [] : Array.from({ length: Math.min(4, Math.max(2, (navigator.hardwareConcurrency || 4) >> 1)) },
  () => new Worker(new URL("./unpack.worker.ts", import.meta.url), { type: "module" }));
const waiting = new Map<number, [(u: any) => void, (e: Error) => void]>();
let nextId = 0;
for (const w of POOL) w.onmessage = (e: MessageEvent<{ id: number; out?: unknown; error?: string }>) => {
  const p = waiting.get(e.data.id);
  waiting.delete(e.data.id);
  if (p) e.data.error === undefined ? p[0](e.data.out) : p[1](new Error(e.data.error));
};
function unpack(buf: ArrayBuffer, rows: number, bpp: number): Promise<Uint8Array> {
  if (!POOL.length) return inflate(buf).then((u) => undelta(u, rows, bpp));
  const id = nextId++;
  return new Promise((res, rej) => { waiting.set(id, [res, rej]); POOL[id % POOL.length].postMessage({ id, buf, rows, bpp }, [buf]); });
}

/** The three.js viewer's files are fetched and unpacked by a worker, start to end; null: there is no such file. */
const AWAY = WORLD && POOL.length > 0;
function away<T>(name: string, as: Shape | "image" | undefined, rows: number, bpp: number, wanted: (() => boolean) | undefined, rank: Rank): Promise<T> {
  const url = new URL(BASE + dir + name, location.href).href;
  return load(() => new Promise<T>((res, rej) => { const id = nextId++; waiting.set(id, [res, rej]); POOL[id % POOL.length].postMessage({ id, url, rows, bpp, as }); }), wanted, rank);
}

/** A block of the three.js viewer: rows of `bytes`, as three/unblock.ts shapes them. */
export function fetchBlock<T>(name: string, as: Shape, rows: number, bytes: number, wanted?: () => boolean, rank: Rank = 0): Promise<T> {
  if (AWAY) return away(name, as, rows, bytes, wanted, rank);
  return get(name, async (r) => {
    if (!r.ok) throw new Error(`${name}: ${r.status}`);
    return shape(as, (await inflate(await r.arrayBuffer())).buffer as ArrayBuffer) as T;
  }, wanted, rank);
}

/** A data tile: rows x (cols * bpp) bytes. Null if the release has no such file. */
export function fetchBin(name: string, rows: number, bpp: number, wanted?: () => boolean, rank: Rank = 0): Promise<Uint8Array | null> {
  if (AWAY) return away(name, undefined, rows, bpp, wanted, rank);
  return get(name, async (r) => (r.ok ? unpack(await r.arrayBuffer(), rows, bpp) : null), wanted, rank);
}

export function fetchImage(name: string, wanted?: () => boolean, rank: Rank = 0): Promise<ImageBitmap | null> {
  if (AWAY) return away(name, "image", 0, 0, wanted, rank);
  return get(name, async (r) => (r.ok ? createImageBitmap(await r.blob(), { premultiplyAlpha: "none", colorSpaceConversion: "none" }) : null),
    wanted, rank);
}
