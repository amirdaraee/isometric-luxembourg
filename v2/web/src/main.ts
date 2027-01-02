// The v2 viewer: navigation, the clock, the compositor, the simulation, labels and hover.
// Test hooks for the headless checks live on window.__v2 (scripts/viewer_checks.mjs).

import { WORLD, fetchBin, fetchBytes, fetchIndex, fetchJSON, headingUrl, inflate, setHeadingDir, setPacked, undelta, levelScale, type ReleaseIndex } from "./data.ts";
import { visiblePages } from "./windows.ts";
import { covers, pagesTouched, readRegion, shadowRegion, type Tops } from "./heightmap.ts";
import { MOVES_FROM, Pace } from "./three/pace.ts";
import { unlean } from "./three/lean.ts";
import { KEPT_AREAS, Sharpness, stillSharpness } from "./three/quality.ts";
import { fromUF, getTilt, HEADINGS, nextHeading, project, setTilt, tiltSC, unproject } from "./heading.ts";
import type { WorldCompositor, WorldInfo } from "./three/world.ts";
import { dayOf } from "./crops.ts";
import { Farm, FARM_FROM, type FarmInfo } from "./farm.ts";
import { Parked, PARKED_FROM, PARKED_SHADOWS_FROM, type ParkedInfo } from "./parked.ts";
import { withExtras, type Extras } from "./three/extras.ts";
import { axes } from "./three/camera.ts";
import { Planes } from "./planes/fly.ts";
import { joined, Signals, SIGNALS_FROM, type LightRow } from "./signals.ts";
import type { Reply } from "./planes/findel.ts";
import { clampTilt, FIRST, shortWay, wrapHeading } from "./three/camera.ts";
import { Compositor, DEBUG_XDEPTH, DEBUG_XID, LAYER_ID, grade, type LightState, type View } from "./gl/compositor.ts";
import { dayShare } from "./gl/style.ts";
import { BUILDING_CLASSES, cutawayParam, depthWithCutaways, parseCutaway, tileMeets } from "./cutaways.ts";
import type { Map3 } from "./visitor/page.ts";
import type { Found, Named, PlaceRow } from "./visitor/search.ts";
import { declutter, type Label } from "./labels.ts";
import { Ambience } from "./sound.ts";
import { Recorded, type Clip, type Source } from "./sounds/play.ts";
import SOUNDS from "./sounds/list.json";
import { pick, render as renderInfo, type Info } from "./infobox.ts";
import { BIRDS_FROM_PX_M, birdShare, birdsAt, drawBird, makeFlocks, type Flock } from "./birds.ts";
import { noteLink, notesText, parseNotes, viewQuery, type Note } from "./notes.ts";
import { bareOf, luxDate, params, seasonOf, terraceSeason, today, type Season } from "./params.ts";
import { KINDS, LIVE_MS, live, parseWeather, picked, type Weather, type WeatherKind } from "./weather.ts";
import { sunPosition, sunVector } from "./sun.ts";
import type { TransitData } from "./sim/transit.ts";
import { luxDayMask, luxSeconds, unshare } from "./sim/transit.ts";
import { TunnelIndex, type TunnelsData } from "./tunnels.ts";
import { Vehicles, busyAt, modelFaults, unpackStreets, type ModelInfo, type VehiclesData } from "./vehicles.ts";
import { day, type Day } from "./calendar.ts";
import { eventSparks, eventsMove, eventsOn, instances, SPARK_FLOATS, type EventInfo } from "./events.ts";

const HIDDEN_MS = 60000;
const DAY = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Luxembourg" });     // (made once: a day's sunrise asks hundreds of times)

const t0 = performance.now();
const canvas = document.getElementById("map") as HTMLCanvasElement;
const labelsEl = document.getElementById("labels") as HTMLDivElement;
const tipEl = document.getElementById("tip") as HTMLDivElement;
const notesEl = document.getElementById("notes") as HTMLDivElement;
const DEBUG: Record<string, number> = { albedo: 1, layer: 2, shadow: 3, depth: 4, normal: 5, xid: DEBUG_XID, xdepth: DEBUG_XDEPTH };

declare global { interface Window { __v2: Record<string, unknown> } }
const hooks: Record<string, unknown> = {};
window.__v2 = hooks;

/** make: the three.js viewer's compositor (three/main.ts), for the world in place of the tiles. */
export async function main(make?: (canvas: HTMLCanvasElement, idx: ReleaseIndex) => WorldCompositor) {
  // the camera's heading (heading.ts): ?heading=, if the release has it; a turn changes it (and the release)
  let heading = params.heading;
  if (make) setTilt(params.tilt); else setHeadingDir(heading);
  let idx: ReleaseIndex;
  const extras = make ? fetchJSON<Extras>("x/index.json").catch(() => null) : null;      // (beside the index, not after it)
  try { idx = make ? await fetchIndex<ReleaseIndex>() : await fetchJSON<ReleaseIndex>("index.json"); } catch (e) {
    if (!heading || make) throw e;
    heading = 0; setHeadingDir(0);
    idx = await fetchJSON<ReleaseIndex>("index.json");
  }
  setPacked(idx.packed);
  if (make) {
    const w = idx as ReleaseIndex & { world: WorldInfo };
    w.world = unlean(w.world);
    const x = await extras;
    if (x) { w.world = withExtras(w.world, x); hooks.extras = true; }
  }
  // the area's own name in the title (it read "test area" over the centre, 6 Dec 2026)
  const areaName = ({ test: "test area", centre: "the centre" } as Record<string, string>)[idx.area] ?? idx.area;
  if (params.owner) document.title = `Isometric Luxembourg v2 (${areaName})`;
  const h1 = document.querySelector("#panel h1");
  if (h1) h1.textContent = `Isometric Luxembourg v2 · ${areaName}`;
  if (make) idx.camera.heading = heading;
  const world = make ? make(canvas, idx) : null;           // the three.js viewer's: what only it can do is asked of it
  const comp: Compositor = world ?? new Compositor(canvas, idx);
  let dpr = Math.min(window.devicePixelRatio || 1, 2);
  // the three.js page has a most of pixels, and fewer while it moves (three/quality.ts); what it found is where the next visit begins
  const SHARP_KEY = "v2-sharp-share";
  let sharp: Sharpness | null = null;
  const still = () => stillSharpness(window.devicePixelRatio || 1, canvas.clientWidth, canvas.clientHeight);
  if (world && !params.nosim) {
    let was = NaN;
    try { was = Number(localStorage.getItem(SHARP_KEY) ?? NaN); } catch { /* no storage */ }
    sharp = new Sharpness(still(), was > 0 ? was : undefined);
    dpr = sharp.still;
  }
  hooks.sharp = sharp;
  const size = () => comp.resize(Math.round(canvas.clientWidth * dpr), Math.round(canvas.clientHeight * dpr));
  size();
  // ------------------------------------------------------------------ view
  const [ex0, ey0, ex1, ey1] = world && (heading || getTilt() !== 30) ? world.extent() : idx.extent_px;
  const fit = Math.min(comp.W / (ex1 - ex0), comp.H / (ey1 - ey0)) * 0.95;
  const view: View = { cx: (ex0 + ex1) / 2, cy: (ey0 + ey1) / 2, scale: fit };
  if (params.v1x !== null && params.v1y !== null) {
    const k = idx.camera.mpp > 0 ? 0.25 / idx.camera.mpp : 2;
    view.cx = (params.v1x + idx.camera.v1_offset_px[0]) * k; view.cy = (params.v1y + idx.camera.v1_offset_px[1]) * k;
    view.scale = 0.5;
  }
  // a visitor who comes by no link to a place begins over the old town, not far above it all
  const START = [77330, 75170, 300, 0.62];
  if (!params.owner && params.ui && params.x === null && params.v1x === null) {
    [view.cx, view.cy] = project(START[0] - idx.camera.origin_en[0], START[1] - idx.camera.origin_en[1], START[2], heading, idx.camera.frame, idx.camera.mpp); view.scale = START[3] * dpr;
  }
  if (params.x !== null) view.cx = params.x;
  if (params.y !== null) view.cy = params.y;
  if (params.z !== null) view.scale = params.z * dpr;
  // ------------------------------------------------------------------ clock and state
  const off = new Set(params.off);
  let hourOverride: number | null = params.hour;
  let season: Season | null = params.season;
  let snowPicked: boolean | null = params.snow;        // the snow switch, once it is used (or ?snow): else as the weather has it
  // the weather (weather.ts): picked (?weather=rain, or the panel), or live: the city's own now, on today's map only.
  // A test's browser and ?nosim never ask for it, so the checks see the same map every time.
  const wq = parseWeather(params.weather);
  let weatherPick: WeatherKind | "live" = wq ?? "live";
  const mayAsk = wq === "live" || (!params.nosim && !navigator.webdriver);
  let liveWeather: Weather | null = null;
  let weatherShown: () => void = () => {};
  let snowShown: (on: boolean) => void = () => {};
  const st: LightState = { sun: [0, 0, 1], el: 45, az: 180, season: "summer", snow: params.snow ?? false, hour: 12,
    debug: DEBUG[params.debug] ?? 0, off, xray: false };
  // tunnel view (tunnel-view.md): the button or ?xray turns it on; holding X shows the other state while held
  const xrayCan = !!idx.tunnels && !!idx.config.xray && !!idx.palette.tunnel;
  let xrayOn = xrayCan && params.xray, xrayHeld = false;
  const setXray = () => { st.xray = xrayCan && xrayOn !== xrayHeld; dirty = true; };
  // landmark cutaways (landmark-cutaways.md): the button or ?cutaway turns them on; off, the buildings are whole
  const cutNames = Object.keys(idx.cutaways?.landmarks ?? {});
  let cutOn = parseCutaway(params.cutaway, cutNames);
  let cutReplaced = new Set<number>();
  const setCutaway = (names: string[]) => {
    cutOn = cutNames.filter((n) => names.includes(n));
    if (cutOn.length) comp.enableCutaways();
    st.cut = cutOn;
    cutReplaced = new Set(cutOn.flatMap((n) => idx.cutaways!.landmarks[n].replaces_index));
    dirty = true;
  };
  let dayChanged: () => void = () => {};
  /** A visitor's season is a day in its midst, so the sun stands as it then does. */
  const SEASON_DAY = (s: Season) => ({ y: new Date().getFullYear(), ...{ spring: { m: 4, d: 22 }, summer: { m: 7, d: 12 }, autumn: { m: 10, d: 18 }, winter: { m: 1, d: 17 } }[s] });
  let visitorSees: () => void = () => {};
  const now = () => {
    if (hourOverride === null && !params.owner && season && !params.date) { const t = new Date(), d = SEASON_DAY(season), s = luxSeconds(t) / 3600; return luxDate(d.y, d.m, d.d, s); }
    if (hourOverride === null) return params.date ? today() : new Date();
    const d = params.date ?? (!params.owner && season ? SEASON_DAY(season) : null) ?? (() => { const t = new Date(); return { y: t.getFullYear(), m: t.getMonth() + 1, d: t.getDate() }; })();
    return luxDate(d.y, d.m, d.d, hourOverride);
  };
  // names are light once the style's blue hour is what shows (index.html #labels.dark)
  const namesLight = () => document.getElementById("labels")!.classList.toggle("dark", !off.has("style") && !off.has("look") && !off.has("light") && dayShare(st.el) < 0.5);
  const updateSun = () => {
    const t = now();
    const p = sunPosition(t);
    st.az = p.az; st.el = p.el; st.sun = sunVector(p.az, p.el);
    namesLight();
    st.hour = luxSeconds(t) / 3600;
    st.season = season ?? seasonOf(t);
    st.terraces = terraceSeason(t);
    { const [, m, d] = DAY.format(t).split("-").map(Number); st.day = dayOf(m, d); }
    // leafless by the day; a season chosen by hand: in winter, and in no other
    st.bare = season ? season === "winter" : bareOf(t);
    // the weather: picked, or live while the map shows today (a date picked is drawn clear)
    st.weather = weatherPick !== "live" ? picked(weatherPick) : (params.date === null && mayAsk ? liveWeather : null);
    // snow lies as the weather has it, and in a winter chosen by hand; the switch has the last word
    st.snow = snowPicked ?? (st.weather?.snowLies || season === "winter");
    weatherShown();
    snowShown(st.snow);
    dayChanged();                             // the events are the day's
    visitorSees();
  };
  updateSun();
  comp.zTop = idx.config ? 0 : 0;
  // the highest anything stands (terrain + 80 m), as the reference march
  comp.zTop = 1e9;
  let dirty = true;
  let showCutaway = () => {};
  // at rest what arrives is gathered: a picture for each took the time the rest needed to arrive
  let arrived = false;
  comp.onTile = () => { if (world?.ahead) arrived = true; else dirty = true; };
  if (world) world.onSeen = () => { depthsAt++; dirty = true; };
  setXray();
  setCutaway(cutOn);
  // ------------------------------------------------------------------ first view
  let first = 0;
  hooks.view = view; hooks.state = st; hooks.comp = comp; hooks.idx = idx;
  hooks.setView = (cx: number, cy: number, scale: number) => { view.cx = cx; view.cy = cy; view.scale = scale; dirty = true; };
  hooks.setHour = (h: number) => { hourOverride = h; updateSun(); dirty = true; };
  // a switch changed, by the panel or by a test's hook: what stands on the map (the events' objects and the sites',
  // each with its own switch) is made anew, in one place
  const offChanged = () => { namesLight(); showEvents(); dirty = true; };
  hooks.setOff = (names: string[]) => { off.clear(); names.forEach((n) => off.add(n)); offChanged(); };
  hooks.setDebug = (d: string) => { st.debug = DEBUG[d] ?? 0; dirty = true; };
  hooks.missing = () => comp.missing(view, off, cutOn) + comp.pending + (world && !world.seenNow ? 1 : 0);
  hooks.lacking = () => comp.missing(view, off, cutOn);           // of the view alone, not what is fetched round it
  hooks.renderNow = () => { draw(); };
  // the light a cutaway's opening is given now (the checks compare the frame with it)
  hooks.openLight = () => { const g = grade(idx.config, st.el); return { light: g.open.map((v) => v * idx.config.sun.ambient), desat: g.moon > 0 ? g.desat : 0, el: st.el }; };
  // the checks' probe vehicles (boxes at given places), drawn in place of the simulation's while set
  let probes: { count: number; inst: Float32Array; size: Float32Array } | null = null;
  hooks.setProbes = (inst: number[] | null, size: number[] = []) => {
    probes = inst ? { count: inst.length / 4, inst: new Float32Array(inst), size: new Float32Array(size) } : null;
    dirty = true;
  };
  hooks.setXray = (on: boolean) => { xrayOn = on; setXray(); };
  hooks.setCutaway = (names: string[] | boolean) => { setCutaway(names === true ? cutNames : names === false ? [] : names); showCutaway(); };
  // ------------------------------------------------------------------ parked cars (vehicles.ts setParking)
  // a place is taken where the shadows' height map has a building, a structure (a wall, a bridge) or a tree's trunk
  let hm: { grid: ReleaseIndex["light"]; A: Uint8Array; B: Uint8Array } | null = null, parkedFor: unknown = null;
  const park = () => {
    if (!hm || !veh || parkedFor === veh || off.has("parked")) return;
    parkedFor = veh;
    const { grid: L, A, B } = hm, o = idx.camera.origin_en;
    veh.setParking((le, ln, z) => {
      const i = Math.floor((le + o[0] - L.e0) / L.step), j = Math.floor((ln + o[1] - L.n0) / L.step);
      if (i < 0 || j < 0 || i >= L.width || j >= L.height) return true;
      const k = (j * L.width + i) * 4;
      return A[k + 2] > 0 || B[k + 1] > 0 || Math.abs(L.zbase + (A[k] + A[k + 1] * 256) / 100 - z) > 0.7;
    });
    hooks.parked = veh.parked.length;
    dirty = true;
  };
  // ------------------------------------------------------------------ shadows (loaded after the first view)
  let requested = "", installed = "", loading = false, retryAt = 0;
  // (the last few areas', as they are: on coming back to one it is there at once)
  const shades = new Map<string, { A: Uint8Array; B: Uint8Array; grid: ReleaseIndex["light"]; tops: Tops }>();
  const shade = (key: string, s: { A: Uint8Array; B: Uint8Array; grid: ReleaseIndex["light"]; tops?: Tops }) => {
    const tops = comp.setHeightMap(s.A, s.B, s.grid, s.tops);
    shades.delete(key); if (!key.includes(" ")) shades.set(key, { ...s, tops });
    if (shades.size > KEPT_AREAS) shades.delete(shades.keys().next().value!);
    hm = s;
    parkedFor = null;
    park();
    installed = key;
    hooks.shadowsReady = true;
    dirty = true;
  };
  const had = new Map<string, Uint8Array>();        // the pages the opening asked for, until the others are there too
  const SHADE_FROM_M = 200, SHADE_LONGEST_M = 480;  // how much higher than its shadow a thing's top may be, and the longest shadow
  /** Which pages of the shadows' map the view needs: those under it, and on towards the sun (or the moon) as far as a shadow reaches. */
  const shadowPages = (region: ReturnType<typeof shadowRegion>) => {
    const L = idx.light, o = idx.camera.origin_en, b = [...world!.groundIn(view)], G = idx.config.grade.moon_az_el_deg;
    const [az, el] = st.el > 0 ? [st.az, Math.max(st.el, idx.config.march.min_cast_el_deg ?? 1)] : G;
    const long = Math.min(SHADE_LONGEST_M, SHADE_FROM_M / Math.tan(el * Math.PI / 180)), a = az * Math.PI / 180, x = long * Math.sin(a), y = long * Math.cos(a), pad = 20;
    if (st.el < 3 && st.el > -12) { b[0] -= long; b[1] -= long; b[2] += long; b[3] += long; }          // (between the sun's light and the moon's: from all sides)
    b[0] += Math.min(0, x) - pad; b[1] += Math.min(0, y) - pad; b[2] += Math.max(0, x) + pad; b[3] += Math.max(0, y) + pad;
    return pagesTouched(region, b.map((v, i) => (v + o[i % 2] - (i % 2 ? L.n0 : L.e0)) / L.step));
  };
  const loadShadows = async () => {
    const L = idx.light;
    let grid = L;
    const c = idx.camera, m = c.mpp, [S, C] = tiltSC();
    const [e, n] = fromUF(c.frame.sx0 + view.cx * m, (c.frame.sy1 - view.cy * m - 300 * C) / S, heading);
    const region = L.page && shadowRegion(L.width, L.height, L.page,
      (e + c.origin_en[0] - L.e0) / L.step, (n + c.origin_en[1] - L.n0) / L.step,
      ((comp.W + comp.H / S) * m * Math.SQRT1_2 / view.scale + 480) / L.step);
    const all = region ? [region.stride, region.x, region.y].join("/") : "whole";
    // (before the page opens, only the pages whose shadows can fall in the view)
    const part = region && world && !opened ? shadowPages(region) : null, key = part ? `${all} ${part.join()}` : all;
    requested = key;
    if (installed === key) return;
    const kept = shades.get(key);
    if (kept) return shade(key, kept);
    if (loading || performance.now() < retryAt) return;
    loading = true;
    hooks.shadowsReady = !!region && !!world && covers(installed, all, shadowPages(region));      // (the view may have its own, and the rest come now)
    try {
      let A, B;
      if (region) {
        const { stride, x, y, w, h } = region;
        const shift = (1 - stride) / 2;
        grid = { ...L, width: w, height: h, step: stride * L.step,
          e0: L.e0 + (x * stride + shift) * L.step, n0: L.n0 + (y * stride + shift) * L.step };
        ({ A, B } = await readRegion(region, async (file, rows) => {
          const page = had.get(file) ?? await fetchBin(file, rows, 4, () => requested === key, part ? 45 : 0);
          if (part && page) had.set(file, page);
          return page;
        }, part ?? undefined));
        if (!part) had.clear();
      } else {
        [A, B] = await Promise.all([fetchBin("shadow_a.bin", L.height, 4), fetchBin("shadow_b.bin", L.height, 4)]);
      }
      if (!A || !B || requested !== key) return;
      shade(key, { A, B, grid });
      hooks.shadowsMs = performance.now() - t0;
    } catch (error) {
      if (requested === key) {
        console.warn("Shadow load failed", error);
        retryAt = performance.now() + 5000;
      }
    } finally {
      loading = false;
      if (requested === installed) hooks.shadowsReady = true;
    }
  };
  let flowing = false;
  // ------------------------------------------------------------------ night data
  let windowKey = "", windowView = "", retryWindows = 0;
  let windowCache = new Map<string, Float32Array>();
  const loadWindows = async () => {
    const release = idx, grid = release.night.grid;
    if (!grid) {
      const w = await fetchBytes("windows.bin");
      if (idx === release) { comp.setWindows(new Float32Array(w)); dirty = true; }
      return;
    }
    const names = grid.m && world ? world.windowPages(view, grid as { m: number; pages: string[] }) : visiblePages(grid, view.cx, view.cy, comp.W / view.scale, comp.H / view.scale);
    const key = [grid.m ? 0 : heading, ...names].join("/");
    if (key === windowKey) return;
    windowKey = key;
    try {
      const pages = await Promise.all(names.map(async name => {
        const cached = windowCache.get(name);
        if (cached) return cached;
        const bytes = await inflate(await fetchBytes("windows/" + name + ".bin"));
        if (bytes.byteLength % 36) throw new Error("Damaged window page");
        return new Float32Array(bytes.buffer, bytes.byteOffset, bytes.byteLength / 4);
      }));
      if (windowKey !== key || idx !== release) return;
      hooks.windowsReady = true;
      const rows = new Float32Array(pages.reduce((n, page) => n + page.length, 0));
      let offset = 0;
      windowCache = new Map();
      pages.forEach((page, i) => { rows.set(page, offset); offset += page.length; windowCache.set(names[i], page); });
      comp.setWindows(rows, true);
      dirty = true;
    } catch (error) {
      if (windowKey === key && idx === release) {
        windowKey = windowView = "";
        retryWindows = performance.now() + 5000;
        console.warn("Window load failed", error);
      }
    }
  };
  const loadNight = async () => {
    void loadWindows();
    const l = await fetchBytes("lamps.bin");
    comp.setLamps(new Float32Array(l), idx.night.lamp_floats ?? 3, idx.night.lamp_kinds ?? []);
    // the water's flow, in a release that has it: the water moves while the simulation runs
    if (idx.flow) {
      const F = await fetchBin(idx.flow.file, idx.flow.height, 4);
      if (F) { comp.setFlow(F); flowing = !params.nosim; }
    }
    dirty = true;
  };
  // ------------------------------------------------------------------ models (vehicles, events' objects)
  let models: ModelInfo[] | null = null;
  const loadModels = async () => {
    if (!idx.models) return;                                   // a release built before the models: vehicles are boxes
    const [info, bytes] = await Promise.all([fetchJSON<{ models: ModelInfo[] }>(idx.models.file), fetchBytes(idx.models.mesh)]);
    for (const f of modelFaults(info.models)) console.error(`models: ${f}`);
    models = info.models;
    let mesh = new Float32Array(bytes);
    // the aircraft come with the extras: their models after the world's own
    const air = world && "extras" in hooks ? await Promise.all([fetchJSON<{ models: ModelInfo[] }>("x/planes.json"), fetchBytes("x/planes.bin")]).catch(() => null) : null;
    if (air) {
      const more = new Float32Array(air[1]), first = mesh.length / 10, both = new Float32Array(mesh.length + more.length);
      both.set(mesh); both.set(more, mesh.length); mesh = both;
      models = [...models, ...air[0].models.map((m) => ({ ...m, first: m.first + first }))];
      planes = new Planes(models); hooks.planes = planes;
      void askPlanes();
      // (their places after the page stands: it can do without them for a moment)
      void (async () => {
        const info = await fetchJSON<ParkedInfo>("x/parked.json"), sets = await Promise.all(info.sets.map((s) => fetchBytes(`x/${s.file}`)));
        parked = new Parked(info, sets, models!, [idx.camera.origin_en[0], idx.camera.origin_en[1]]);
        hooks.parked = parked; dirty = true;
      })().catch(() => { /* made before there were any */ });
      void (async () => {
        const info = await fetchJSON<FarmInfo>("x/farms.json");
        if (info.fields.length) { farm = new Farm(info, models!, [idx.camera.origin_en[0], idx.camera.origin_en[1]]); hooks.farm = farm; dirty = true; }
      })().catch(() => { /* the same */ });
    }
    comp.setModels(mesh, models.map((m) => m.first), models.map((m) => m.count), models.map((m) => m.size), models.map((m) => m.kind),
      models.map((m) => m.turns ?? []), models.map((m) => !!m.cone), models.map((m) => m.cast ?? null));
    if (veh) { veh.setModels(models); veh.update(luxSeconds(now()), luxDayMask(now())); }
    hooks.models = models;
    showEvents();
    dirty = true;
  };
  // ------------------------------------------------------------------ the planes of Findel, live (planes/, v2/docs/specs/extras.md rule 10)
  let planes: Planes | null = null;
  let farm: Farm | null = null;
  let parked: Parked | null = null, parkedShown = false;
  const askPlanes = async () => {
    if (!planes || (!mayAsk && !params.planes)) return;
    let next = 30;
    if (!document.hidden && !off.has("planes") && !(pace?.resting(performance.now()))) {
      try {
        const r = await fetch(new URL(document.querySelector<HTMLMetaElement>("meta[name=planes]")?.content ?? "planes", location.href));
        if (r.status === 404) return;                                          // (this page's server has no such service)
        if (r.ok) { const a = (await r.json()) as Reply; planes.take(a.planes, performance.now()); next = a.next; dirty = true; }
      } catch { /* no line: again later */ }
    } else next = 3;
    window.setTimeout(askPlanes, Math.max(2, Math.min(next + 0.5, 300)) * 1000);
  };
  // ------------------------------------------------------------------ events (layer 13)
  let events: EventInfo[] = [];
  let pickedEvent: string | null = params.event;
  let eventsShown = "?";                       // the day and the pick the objects on the map are for
  let eventsNow: EventInfo[] = [];             // the events on, for their points of light (events.ts eventSparks)
  let works: EventInfo | null = null;          // the construction sites' objects
  let furniture: EventInfo | null = null;
  let terraces: EventInfo | null = null, awnings: EventInfo | null = null;      // street life (v2/layers/streetlife.py)
  let monuments: EventInfo | null = null;      // the statues and memorials: always on the map, with their own switch
  const sparkData = new Float32Array(SPARK_FLOATS * 2048);
  const luxDay = (t: Date): Day => {
    const [y, m, d] = DAY.format(t).split("-").map(Number);
    return day(y, m, d);
  };
  let eventsChanged: () => void = () => {};
  let objectsMove = false;
  const showEvents = () => {
    if (!models || (!events.length && !works && !monuments && !terraces && !awnings && !furniture)) return;
    // what always stands, each kind with its own switch
    const always = [works && !off.has("works") ? works : null, monuments && !off.has("monuments") ? monuments : null,
      furniture && !off.has("street") ? furniture : null,
      // a café's terrace stands from April to October; an awning all year
      terraces && !off.has("street") && terraceSeason(now()) ? terraces : null, awnings && !off.has("street") ? awnings : null].filter((g): g is EventInfo => !!g);
    const d = luxDay(now()), key = `${d} ${pickedEvent ?? ""} ${off.has("events") ? 0 : 1} ${always.map((g) => g.id).join(",")}`;
    if (key === eventsShown) return;
    eventsShown = key;
    const on = eventsOn(events, d, pickedEvent);
    eventsNow = on;
    // what stands on the map: the day's events' objects and the construction sites', each with its own switch
    const shown = off.has("events") ? [] : on;
    const o = instances([...shown, ...always], models, idx.camera.origin_en);
    comp.setObjects(o.inst, o.runs, o.key);
    // an event's objects turn and twinkle (a ride, a string of bulbs): they ask for frame after frame
    objectsMove = shown.some((e) => e.objects.length > 0);
    hooks.events = on.map((e) => e.id);
    eventsChanged();
    dirty = true;
  };
  dayChanged = showEvents;
  const loadEvents = async () => {
    if (!idx.events) { hooks.eventsReady = true; return; }     // a release built before the events: none
    const file = await fetchJSON<{ events: EventInfo[]; works?: { objects: number[][] }; monuments?: { objects: number[][] };
      street?: { terraces: number[][]; awnings: number[][]; furniture?: number[][] } }>(idx.events.file);
    events = file.events;
    // the construction sites (v2/layers/works.py): objects that are always on the map
    if (file.works?.objects.length) works = { id: "works", name: "", rule: "", season: null, hour: null, note: "", places: [], objects: file.works.objects };
    // the monuments (v2/layers/monuments.py): the same
    if (file.monuments?.objects.length) monuments = { id: "monuments", name: "", rule: "", season: null, hour: null, note: "", places: [], objects: file.monuments.objects };
    const always = (id: string, objects: number[][]): EventInfo => ({ id, name: "", rule: "", season: null, hour: null, note: "", places: [], objects });
    if (file.street?.terraces.length) terraces = always("terraces", file.street.terraces);
    if (file.street?.awnings.length) awnings = always("awnings", file.street.awnings);
    if (file.street?.furniture?.length) furniture = always("furniture", file.street.furniture);
    hooks.eventList = events;
    showEvents();
    hooks.eventsReady = true;
  };
  // ------------------------------------------------------------------ vehicles
  let veh: Vehicles | null = null;
  let lightRows: LightRow[] | null = null, masts: Signals | null = null;
  let vehOn = false;                           // the warm-up done: the vehicles are shown and step
  const WARM_MS = 8, LATER = -20;              // (LATER: fetched after what is in view, before the land round it; three/world.ts NEAR_RANK)
  /** The ground in view, as a box in the traffic's units (vehicles.ts step); only the three.js page's large areas need it. */
  const looking = (unit: number) => {
    if (!world) return undefined;
    const c = idx.camera, m = c.mpp, [S, C] = tiltSC();
    const [e, n] = fromUF(c.frame.sx0 + view.cx * m, (c.frame.sy1 - view.cy * m - 300 * C) / S, heading);
    const r = (comp.W + comp.H / S) * m * Math.SQRT1_2 / view.scale / 2;
    return { x0: (e - r) / unit, x1: (e + r) / unit, y0: (-n - r) / unit, y1: (-n + r) / unit };
  };
  const loadVehicles = async () => {
    const [vd, td] = await Promise.all([fetchJSON<VehiclesData>("vehicles.json", LATER).then(unpackStreets), fetchJSON<TransitData>("transit.json", LATER).then(unshare)]);
    // the mapped lights, and the masts that show what the cars obey (signals.ts)
    const rows = world && "extras" in hooks ? (await fetchJSON<{ lights: LightRow[] }>("x/lights.json").catch(() => null))?.lights : undefined;
    lightRows = rows ?? null;
    const made = new Vehicles(vd, td, params.seed ?? 20240607,
      idx.polygon_en.map(([e, n]) => [e - idx.camera.origin_en[0], n - idx.camera.origin_en[1]] as [number, number]), true, rows ? new Signals(rows, [], [idx.camera.origin_en[0], idx.camera.origin_en[1]]).forTraffic() : undefined);
    for (let over = false; !over;) {
      const s0 = performance.now();
      while (!over && performance.now() - s0 < WARM_MS) over = !!made.making.next().done;
      if (!over) await new Promise((r) => requestAnimationFrame(r));
    }
    veh = made;
    if (models) veh.setModels(models);
    veh.tunnels = tunnels;
    park();
    // fill the streets: run the simulation for a while first
    // the warm-up in slices of at most WARM_MS a frame: 6,000 steps at once stopped the page for a second
    const warm = params.nosim ? Math.min(params.simtime, 600) : params.simtime;
    const v = veh;
    for (let t = 0; t < warm;) {
      const s0 = performance.now();
      while (t < warm && performance.now() - s0 < WARM_MS) { v.step(0.1, st.hour, undefined, 1, looking(vd.unit_m)); t += 0.1; }
      if (t < warm) await new Promise((r) => requestAnimationFrame(r));
    }
    v.update(luxSeconds(now()), luxDayMask(now()));
    hooks.vehicles = v;
    vehOn = true;
    dirty = true;
  };
  // ------------------------------------------------------------------ tunnel view: the tubes
  let tunnels: TunnelIndex | null = null;
  const loadTunnels = async () => {
    if (!xrayCan) { hooks.tunnelsReady = true; return; }       // a release built before the tunnel view: none to wait for
    comp.enableXray();
    const td = await fetchJSON<TunnelsData>(idx.tunnels!.file);
    comp.setTunnels(td);
    tunnels = new TunnelIndex(td);
    if (veh) { veh.tunnels = tunnels; veh.update(luxSeconds(now()), luxDayMask(now())); }
    hooks.tunnels = td;
    hooks.tunnelsReady = true;
    dirty = true;
  };
  // ------------------------------------------------------------------ labels and hover (layer 8 on the CPU)
  let labels: Label[] = [];
  const bufCache = new Map<string, Promise<{ g: Uint8Array | null; i: Uint8Array | null } | null>>();
  const bufTile = (z: number, name: string) => {
    const key = `${z}/${name}`;
    if (!bufCache.has(key)) {
      const has = idx.layers.buffers.tiles[String(z)]?.[name] !== undefined;
      bufCache.set(key, has ? Promise.all([fetchBin(`buffers/${z}/${name}.g.bin`, 512, 4), fetchBin(`buffers/${z}/${name}.i.bin`, 512, 4)])
        .then(([g, i]) => ({ g, i })) : Promise.resolve(null));
    }
    return bufCache.get(key)!;
  };
  const bufDecoded = new Map<string, { g: Uint8Array | null; i: Uint8Array | null } | null>();
  let depthsAt = 0;                // counts the depth tiles that have arrived (the labels are placed again when one does)
  const bufferAt = (mx: number, my: number, z: number) => {
    if (world) return world.at(mx, my);
    const size = 512 * levelScale(idx, z), tx = Math.floor(mx / size), ty = Math.floor(my / size), name = `${tx}_${ty}`;
    const key = `${z}/${name}`;
    if (!bufDecoded.has(key)) { bufDecoded.set(key, null); bufTile(z, name).then((b) => { bufDecoded.set(key, b); depthsAt++; dirty = true; }); }
    const b = bufDecoded.get(key);
    if (!b || !b.g) return null;
    const px = Math.floor((mx - tx * size) / levelScale(idx, z)), py = Math.floor((my - ty * size) / levelScale(idx, z));
    const o = (py * 512 + px) * 4;
    const code = b.g[o] + b.g[o + 1] * 256;
    const dmin = idx.layers.buffers.tiles[String(z)][name];
    const id = b.i ? b.i[o] | (b.i[o + 1] << 8) | (b.i[o + 2] << 16) | (b.i[o + 3] << 24) : 0;
    const sy = idx.camera.frame.sy1 - (ty * 512 + py + 0.5) * levelScale(idx, z) * idx.camera.mpp;
    return { depth: code === 65535 ? Infinity : (code + dmin) / 100 + Math.sqrt(3) * sy, id: id >>> 0 };
  };
  hooks.bufferAt = bufferAt;
  // a cutaway's depth tiles on the CPU, for the labels' and the pointer's depth test while it is on
  const cutDecoded = new Map<string, Uint8Array | null>();
  const cutDepthAt = (mx: number, my: number, z: number) => {
    let depth = Infinity;
    const size = 512 * levelScale(idx, z), tx = Math.floor(mx / size), ty = Math.floor(my / size), name = `${tx}_${ty}`;
    for (const n of cutOn) {
      const lm = idx.cutaways!.landmarks[n];
      const dmin = lm.tiles[String(z)]?.[name];
      if (dmin === undefined || !tileMeets(lm.bbox_px, z, tx, ty)) continue;
      const key = `${n}/${z}/${name}`;
      if (!cutDecoded.has(key)) {
        cutDecoded.set(key, null);
        fetchBin(`cutaways/${key}.g.bin`, 512, 4).then((g) => { cutDecoded.set(key, g); depthsAt++; dirty = true; });
      }
      const g = cutDecoded.get(key);
      if (!g) return NaN;                               // still loading: not known yet
      const px = Math.floor((mx - tx * size) / levelScale(idx, z)), py = Math.floor((my - ty * size) / levelScale(idx, z));
      const o = (py * 512 + px) * 4, code = g[o] + g[o + 1] * 256;
      if (code === 65535) continue;
      const sy = idx.camera.frame.sy1 - (ty * 512 + py + 0.5) * levelScale(idx, z) * idx.camera.mpp;
      depth = Math.min(depth, (code + dmin) / 100 + Math.sqrt(3) * sy);
    }
    return depth;
  };
  /** The nearest surface's depth at a map pixel, as the frame shows it: layer 8, or the cutaway where it replaces. */
  const depthAt = (mx: number, my: number, z: number): number | null => {
    const b = bufferAt(mx, my, z);
    if (!b) return null;
    if (world || !cutOn.length || off.has("buildings")) return b.depth;
    const d = depthWithCutaways(b, cutReplaced, cutDepthAt(mx, my, z));
    return Number.isNaN(d) ? null : d;
  };
  const labelHidden = (px: number, py: number, depth: number, z: number) => {
    const d = depthAt(px, py, z);
    return d !== null && Number.isFinite(d) && d < depth - 1.5 * levelScale(idx, z);
  };
  hooks.depthAt = depthAt;
  hooks.labelHidden = labelHidden;
  const loadLabels = async () => { labels = await fetchJSON<Label[]>("labels.json"); if (world) aimLabels(); dirty = true; };
  /** The labels' places for the camera now (labels.json has the first camera's, and the places themselves). */
  const aimLabels = () => {
    const c = idx.camera, o = c.origin_en;
    for (const l of labels as (Label & { e?: number; n?: number; z?: number })[]) if (l.e !== undefined && l.n !== undefined)
      [l.px, l.py, l.depth] = project(l.e - o[0], l.n - o[1], l.z ?? 300, heading, c.frame, c.mpp);
    labelsFor = "";
  };
  const measureCtx = document.createElement("canvas").getContext("2d")!;
  // The labels are placed when what they depend on changes (the view, the window, the labels, the depth tiles that
  // hide them, what is switched off, the cutaways), not at every frame: with vehicles moving every frame is drawn.
  let labelsFor = "", chosen: Found | null = null;           // (the place a visitor looked for: marked whatever stands before it)
  const placeLabels = () => {
    const key = [view.cx, view.cy, view.scale, heading, getTilt(), comp.W, comp.H, labels.length, depthsAt, [...off].join(), cutOn.join()].join("|");
    if (key === labelsFor) return;
    labelsFor = key;
    if (off.has("labels")) { labelsEl.replaceChildren(); return; }
    const z = comp.level(view);
    const shown = declutter(labels, view.scale / dpr, (l) => [(l.px - view.cx) * view.scale / dpr + comp.W / dpr / 2,
      (l.py - view.cy) * view.scale / dpr + comp.H / dpr / 2], (l) => {
      measureCtx.font = l.prio <= 2 ? "600 13px system-ui" : "12px system-ui";
      return measureCtx.measureText(l.name).width;
    }, (l) => labelHidden(l.px, l.py, l.depth, z), { w: comp.W / dpr, h: comp.H / dpr });
    hooks.labelsShown = shown.map((s) => ({ name: s.l.name, box: s.box }));
    if (chosen) {
      const [x, y] = project(chosen.e - idx.camera.origin_en[0], chosen.n - idx.camera.origin_en[1], chosen.z, heading, idx.camera.frame, idx.camera.mpp);
      const X = (x - view.cx) * view.scale / dpr + comp.W / dpr / 2, Y = (y - view.cy) * view.scale / dpr + comp.H / dpr / 2, w = chosen.name.length * 5 + 20;
      const clear = shown.filter((s) => s.l.name !== chosen!.name && !(Math.abs(s.x - X) < w + (s.box.x1 - s.box.x0) / 2 && s.box.y0 < Y + 6 && s.box.y1 > Y - 52));
      shown.splice(0, shown.length, ...clear);
      shown.push({ l: { name: chosen.name, cat: "chosen", src: "chosen", px: x, py: y, depth: 0, prio: 1 }, x: X, y: Y, box: { x0: X - w, y0: Y - 52, x1: X + w, y1: Y } });
    }
    labelsEl.replaceChildren(...shown.map((s) => {
      const d = document.createElement("div");
      d.className = `lab p${Math.min(s.l.prio, 5)}`;
      d.dataset.cat = s.l.cat;
      d.style.left = `${s.x}px`; d.style.top = `${s.y}px`;
      if (s.l.cat === "chosen") d.classList.add("chosen"); else if (s.l.prio <= 2) d.appendChild(document.createElement("i")).className = "pin";
      d.appendChild(document.createElement("span")).textContent = s.l.name;
      return d;
    }));
  };
  // ------------------------------------------------------------------ drawing
  const draw = () => {
    const t = performance.now();
    const cars = probes ?? (veh && vehOn && !off.has("vehicles") ? { count: veh.count, inst: veh.inst, size: veh.size, deep: veh.deep, lamps: veh.lamps, tilt: veh.tilt,
      ...(models ? { model: veh.model, tint: veh.tint } : {}) } : null);
    if (parked && !probes) {
      const k = view.scale / idx.camera.mpp / dpr, on = k >= PARKED_FROM && !off.has("parked");
      if (!on) { if (parkedShown) comp.setParked(null); parkedShown = false; }
      else {
        const q = looking(1)!, more = 150, rest = luxDayMask(now()) !== 1;
        if (parked.near({ x0: q.x0 - more, y0: -q.y1 - more, x1: q.x1 + more, y1: -q.y0 + more }, st.hour, rest, k >= PARKED_SHADOWS_FROM) || !parkedShown)
          comp.setParked(parked.inst.subarray(0, parked.count * 8), parked.model, parked.casts, parked.key);
        parkedShown = true;
      }
    }
    let lit = cars;
    if (lightRows && models && veh && vehOn && !probes && view.scale / dpr >= SIGNALS_FROM && !off.has("street") && !off.has("vehicles")) {
      masts ??= new Signals(lightRows, models, [idx.camera.origin_en[0], idx.camera.origin_en[1]]);
      const q = looking(1)!, more = 150;                                      // (that box is for ground 300 m high: the plateaus' is further off)
      masts.update({ x0: q.x0 - more, y0: q.y0 - more, x1: q.x1 + more, y1: q.y1 + more }, (i) => veh!.traffic.lightOf(i));
      hooks.signals = masts;
      lit = joined(masts, cars);
    }
    if (farm && models && !probes && view.scale / idx.camera.mpp / dpr >= FARM_FROM && !off.has("farm") && !off.has("vehicles")) {
      const q = looking(1)!, more = 150;
      farm.update({ x0: q.x0 - more, y0: -q.y1 - more, x1: q.x1 + more, y1: -q.y0 + more }, st.day ?? 180, luxSeconds(now()), !st.snow && !(st.weather && (st.weather.rain > 0 || st.weather.snowfall > 0)));
      lit = joined(farm, lit);
    }
    if (planes && !probes && !off.has("planes")) {
      planes.update(t, [idx.camera.origin_en[0], idx.camera.origin_en[1]], axes(heading).fwd, idx.depth_cm[0] / 100 + 60, st.sun as [number, number, number]);
      comp.render(view, st, joined(planes, lit));
    } else comp.render(view, st, lit);
    hooks.lastFrameMs = performance.now() - t;
    hooks.xrayDrawn = !!st.xray;
    hooks.cutawayDrawn = (st.cut ?? []).join(",");
    placeLabels();
    placeNotes();
    if (view.cx !== addr.cx || view.cy !== addr.cy || view.scale !== addr.scale || hourOverride !== addr.hour || heading !== addr.heading || getTilt() !== addr.tilt) {
      addr = { cx: view.cx, cy: view.cy, scale: view.scale, hour: hourOverride, heading, tilt: getTilt() };
      clearTimeout(addrTimer);
      addrTimer = window.setTimeout(writeAddress, 300);
    }
  };
  // the address follows the view once it rests, so the view on screen can be opened again from its address
  let addr = { cx: view.cx, cy: view.cy, scale: view.scale, hour: hourOverride, heading, tilt: getTilt() };
  let addrTimer = 0;
  const writeAddress = () => {
    const u = new URL(location.href);
    history.replaceState(null, "", u.pathname + viewQuery(u.search, { x: view.cx, y: view.cy, z: view.scale / dpr, hour: hourOverride, heading: world ? wrapHeading(heading) : heading,
      ...(world ? { tilt: getTilt() } : {}) }) + u.hash);
  };
  let placeNotes = () => {};
  let lastT = performance.now();
  let frames = 0;
  // On the live clock the sun is placed every SUN_MS, not every frame: it moves 0.04 degrees in ten seconds, and the
  // shadows are kept for as long as it stays (compositor.md "Shadows are kept").
  const SUN_MS = 10000;
  let sunAt = performance.now();
  // A frame that only the moving vehicles ask for is drawn at most sixty times a second (a 120 Hz screen would
  // draw the whole map twice as often for them); a frame the reader asks for (a drag, a zoom, a switch) is drawn
  // at once.
  const GATHER_MS = 50;
const SIM_FRAME_MS = 16;
  let simDirty = false, drawnAt = 0;
  let movedFrom = "";
  // The three.js page rests when it is left alone (pace.ts). Today's viewer goes on as it was.
  const pace = world ? new Pace(performance.now()) : null;
  if (pace) for (const n of ["pointermove", "pointerdown", "wheel", "keydown", "input", "touchstart", "focus"])
    window.addEventListener(n, () => pace.touch(performance.now()), { capture: true, passive: true });
  hooks.pace = pace;
  // The page opens once, on a whole picture (three.html #curtain): all of the view, its shadows and its names. On a slow line it opens after
  // PATIENCE_MS if every place has at least its stand-in, with the shadows and names; what is finer then comes in its place.
  const PATIENCE_MS = 6000, AT_LAST_MS = 25000, curtain = document.getElementById("curtain");
  let opened = !curtain, lookedAt = 0, most = 1, named = false;
  hooks.open = opened;
  const openUp = (t: number) => {
    if (!curtain || t - lookedAt < 100) return;
    lookedAt = t;
    const left = comp.missing(view, off, cutOn), age = t - t0;
    most = Math.max(most, left);
    (curtain.querySelector("i") as HTMLElement).style.width = `${Math.round(100 * Math.max(0.04, (1 - left / most) * (hooks.shadowsReady && first ? 1 : 0.9)))}%`;
    const lit = !!hooks.shadowsReady && named && (st.el > 0 || !!hooks.windowsReady);
    if (!(lit && ((first && !left) || (age > PATIENCE_MS && world!.whole && frames > 1))) && age < AT_LAST_MS) return;
    opened = true; hooks.open = true; hooks.openMs = age;
    world!.ahead = true; dirty = true;
    void loadShadows();                          // (the rest of them)
    curtain.classList.add("up");
    setTimeout(() => curtain.remove(), 700);
  };
  if (world) { void loadShadows(); void loadLabels().finally(() => { named = true; }); }
  // (a page out of sight for a minute keeps only what one view needs: the computer is the reader's)
  let away = 0;
  if (world) document.addEventListener("visibilitychange", () => {
    clearTimeout(away);
    if (document.hidden) away = window.setTimeout(() => { world!.giveBack(); for (const k of shades.keys()) if (k !== installed) shades.delete(k); }, HIDDEN_MS);
  });
  let alive = false;                           // what moves and what happens is being loaded
  const loop = () => {
    const t = performance.now();
    const due = pace ? pace.due(t) : Math.min((t - lastT) / 1000, 0.1);
    lastT = t;
    if (!opened) openUp(t);
    else if (sharp) {
      const at = [view.cx, view.cy, (view.scale / dpr).toPrecision(9), heading, getTilt()].join("|"), v = sharp.at(t, movedFrom !== "" && at !== movedFrom);
      movedFrom = at;
      if (v !== dpr) {
        view.scale *= v / dpr; dpr = v; world!.fine = sharp.still / v; size(); dirty = true;
        if (v === sharp.still) try { localStorage.setItem(SHARP_KEY, String(sharp.share)); } catch { /* no storage */ }
      }
    }
    if (arrived && (t - drawnAt >= GATHER_MS || (sharp && dpr !== sharp.still))) dirty = true;
    if (due !== null) living(t, pace ? pace.clock(t) : t, due);
    if (first && idx.light.page) void loadShadows();
    if (first && idx.night.grid && t >= retryWindows) {
      const stamp = [view.cx, view.cy, view.scale, comp.W, comp.H, heading, getTilt()].join("/");
      if (stamp !== windowView) { windowView = stamp; void loadWindows(); }
    }
    // (behind the curtain only what brings the picture on is drawn, not each thing that arrives)
    if (!opened && t - drawnAt < 100) { requestAnimationFrame(loop); return; }
    if (dirty || (simDirty && (pace || t - drawnAt >= SIM_FRAME_MS))) {
      dirty = false; simDirty = false; arrived = false; drawnAt = t;
      if (world) world.moving = !!sharp && dpr !== sharp.still;
      draw();
      frames++;
      if (!first && comp.missing(view, off, cutOn) === 0 && comp.pending === 0) {
        first = performance.now() - t0;
        hooks.firstViewMs = first;
        void loadShadows();
        loadNight();
        if (!world) loadLabels();
      }
      // (a 3D map is open before its last fine piece is there: what moves need not wait for that)
      if (!alive && (first || (world && opened))) {
        alive = true;
        loadModels();
        loadEvents();
        loadVehicles();
        loadTunnels();
      }
    }
    if (comp.settling) dirty = true;          // the kept shadows are owed a frame once the view rests
    if (world?.owed(t)) dirty = true;            // ... and what the pointer and the labels ask, a reading back
    hooks.frames = frames;
    requestAnimationFrame(loop);
  };
  // What moves by itself: at page time t, by the clock c (which stands while the map rests), dt seconds after the last.
  function living(t: number, c: number, dt: number) {
    const near = !world || view.scale / dpr >= MOVES_FROM;
    if (veh && vehOn && near && !params.nosim && !off.has("vehicles")) {
      if (hourOverride === null && t - sunAt >= SUN_MS) { sunAt = t; updateSun(); }
      const sec = hourOverride === null ? luxSeconds(now()) : (hourOverride * 3600 + (c - t0) / 1000) % 86400;
      veh.step(dt, st.hour, sec, luxDayMask(now()), looking(veh.data.unit_m));
      veh.update(sec, luxDayMask(now()));
      simDirty = true;
    }
    if (planes?.count && !params.nosim) simDirty = true;
    // an event's points of light: lights in trees, torches, fireworks (those that move ask for frame after frame)
    if (eventsNow.length && !off.has("events")) {
      const sec = hourOverride === null ? luxSeconds(now()) : (hourOverride * 3600 + (params.nosim ? 0 : (c - t0) / 1000)) % 86400;
      comp.setSparks(sparkData, eventSparks(eventsNow, sec, idx.camera.origin_en, sparkData));
      if (!params.nosim && eventsMove(eventsNow, sec)) simDirty = true;
    } else comp.setSparks(null);
    // what turns and twinkles goes by the page's own clock too; with ?nosim it stands
    if (objectsMove && !params.nosim) { st.clock = (c - t0) / 1000; simDirty = true; }
    // what falls (rain, snow) goes by it too
    if (st.weather && (st.weather.rain > 0 || st.weather.snowfall > 0) && !off.has("weather") && !params.nosim) {
      st.weatherClock = (c - t0) / 1000; simDirty = true;
    } else st.weatherClock = undefined;
    drawBirds(c);
    // the water moves by the page's own clock (it is not the hour's business), while there is a simulation at all
    if (flowing && near) { st.water = (c - t0) / 1000; simDirty = true; }
  }
  requestAnimationFrame(loop);
  // ------------------------------------------------------------------ birds (birds.ts), by day, over named places
  const birdsEl = document.getElementById("birds") as HTMLCanvasElement;
  const birdG = birdsEl.getContext("2d")!;
  let flocks: Flock[] | null = null;
  let birdsDrawn = false;
  function drawBirds(t: number) {
    const share = birdShare(st.el);
    const show = !params.nosim && !off.has("birds") && share > 0 && labels.length > 0
      && view.scale / dpr / idx.camera.mpp >= BIRDS_FROM_PX_M;
    if (!show) { if (birdsDrawn) { birdG.clearRect(0, 0, birdsEl.width, birdsEl.height); birdsDrawn = false; } return; }
    if (!flocks) {
      const o = idx.camera.origin_en;
      const places = (labels as (Label & { e?: number; n?: number; z?: number })[])
        .filter((l) => (l.src === "quarter" || l.cat === "bridge" || l.cat === "fortification") && l.e !== undefined)
        .map((l) => [l.e! - o[0], l.n! - o[1], l.z ?? 300] as [number, number, number]);
      flocks = makeFlocks(places);
      hooks.flocks = flocks;
    }
    if (birdsEl.width !== comp.W || birdsEl.height !== comp.H) { birdsEl.width = comp.W; birdsEl.height = comp.H; }
    birdG.clearRect(0, 0, birdsEl.width, birdsEl.height);
    const sec = (t - t0) / 1000, cam = idx.camera;
    const sPx = view.scale / cam.mpp;                             // device px a metre
    const toScreen = (e: number, n: number, z: number) => {
      const [mx, my] = project(e, n, z, heading, cam.frame, cam.mpp);
      return [(mx - view.cx) * view.scale + comp.W / 2, (my - view.cy) * view.scale + comp.H / 2];
    };
    const night = st.el < 2;
    birdG.globalAlpha = share;
    let drawn = 0;
    const pts: number[][] = [];
    for (const f of flocks) {
      const bs = birdsAt(f, sec);
      bs.forEach((b, i) => {
        if (i / bs.length >= share + 0.01) return;               // fewer at dusk
        const [x, y] = toScreen(...b.p);
        if (x < -20 || y < -20 || x > comp.W + 20 || y > comp.H + 20) return;
        const [x2, y2] = toScreen(b.p[0] + Math.cos(b.heading), b.p[1] + Math.sin(b.heading), b.p[2]);
        drawn++;
        if (pts.length < 40) pts.push([Math.round(x), Math.round(y)]);
        drawBird(birdG, x, y, sPx, Math.atan2(y2 - y, x2 - x), b.wing, night ? "#b9bdd0" : "#f4f2ec", "#232634");
      });
    }
    birdG.globalAlpha = 1;
    birdsDrawn = true;
    hooks.birdsOnScreen = drawn; hooks.birdPts = pts;
  }
  // ------------------------------------------------------------------ a landmark's box (infobox.ts)
  const infoEl = document.getElementById("info") as HTMLElement;
  let infos: Record<string, Info> | null = null, infoOpen = "", cutBefore: string[] | null = null;
  const closeInfo = () => {
    infoEl.hidden = true; infoOpen = "";
    if (cutBefore) { setCutaway(cutBefore); showCutaway(); cutBefore = null; dirty = true; }
    hooks.infoOpen = "";
  };
  const openInfo = (slug: string) => {
    const info = infos?.[slug];
    if (!info) return;
    if (infoOpen) closeInfo();
    infoOpen = slug;
    // its cutaway, when it has one, opens with it (and closes with it, as it was before)
    const cut = params.owner ? cutNames.find((n) => idx.cutaways!.landmarks[n].slug === slug) : undefined;     // (a visitor's buildings stay whole)
    if (cut && !cutOn.includes(cut)) { cutBefore = [...cutOn]; setCutaway([...cutOn, cut]); showCutaway(); dirty = true; }
    renderInfo(infoEl, info, (f) => headingUrl(0, f), closeInfo, !!cut);
    hooks.infoOpen = slug;
  };
  hooks.openInfo = openInfo;
  const tapAt = async (x: number, y: number) => {
    if (!idx.info) return;
    if (!infos) infos = await fetch(headingUrl(0, idx.info.file)).then((r) => r.json()).catch(() => ({}));
    const r = canvas.getBoundingClientRect();
    // a cutaway landmark's building, tapped, is that landmark; else the landmark whose place is nearest the tap
    const [mx, my] = toMap(x, y);
    const b = bufferAt(mx, my, comp.level(view));
    const obj = b && b.id ? b.id >>> 8 : -1;
    let slug = cutNames.map((n) => idx.cutaways!.landmarks[n]).find((l) => l.replaces_index.includes(obj))?.slug ?? null;
    if (!slug) {
      const places = labels.filter((l) => l.src === "landmark" && l.slug && infos![l.slug])
        .map((l) => ({ slug: l.slug!, x: r.left + (l.px - view.cx) * view.scale / dpr + r.width / 2, y: r.top + (l.py - view.cy) * view.scale / dpr + r.height / 2 }));
      slug = pick(x, y, places);
    }
    if (slug) openInfo(slug); else if (infoOpen) closeInfo();
  };
  window.addEventListener("keydown", (e) => { if (e.key === "Escape" && infoOpen) closeInfo(); });
  // ------------------------------------------------------------------ sound (sound.ts): off until turned on
  const soundBtn = document.getElementById("sound") as HTMLButtonElement;
  const volumeIn = document.getElementById("volume") as HTMLInputElement;
  // the three.js page plays recordings (sounds/play.ts); today's flat viewer the sounds it makes itself
  const rec = world ? new Recorded(SOUNDS.clips as Clip[], (f) => new URL(`./sounds/${f}.mp3`, import.meta.url).href) : null, made = rec ? null : new Ambience();
  const amb = (rec ?? made)!;
  hooks.ambience = amb;
  try { const v = localStorage.getItem("v2.volume"); if (v !== null) { amb.volume = +v; volumeIn.value = v; } } catch { /* no storage */ }
  const showSound = () => { soundBtn.textContent = amb.on ? "on" : "off"; soundBtn.setAttribute("aria-pressed", String(amb.on)); };
  soundBtn.addEventListener("click", async () => { if (amb.on) await amb.stop(); else { await amb.start(); hearScene(); } showSound(); });
  volumeIn.addEventListener("input", () => {
    amb.volume = +volumeIn.value;
    amb.master?.gain.setTargetAtTime(amb.volume, 0, 0.1);
    try { localStorage.setItem("v2.volume", volumeIn.value); } catch { /* no storage */ }
  });
  /** What the screen shows (a grid of points read for their kind), and the hour's weather and traffic, to the sound. */
  const PLACES: [string, number, number][] = [["bell", 77322, 75042]];            // the cathedral; ... and the squares with terraces and the fountains, when they are in (x/places.json)
  let placesAsked = false, was = new Set<string>();
  const sources = (): Source[] => {
    const o = idx.camera.origin_en, out: Source[] = [], half = comp.W / 2 / view.scale, k = view.scale / dpr / idx.camera.mpp, near = Math.max(0, Math.min(1, (Math.log2(Math.max(k, 0.05)) + 1.5) / 4));
    if (!placesAsked && hooks.extras) {
      placesAsked = true;
      fetch(headingUrl(0, "x/places.json")).then((r) => r.json()).then((rows: [string, string, number, number][]) => { for (const [kind, , e, n] of rows) if (kind === "fountain" || kind === "street") PLACES.push([kind === "street" ? "crowd" : kind, e, n]); }, () => {});
      for (const l of labels as unknown as Named[]) if (l.cat === "square" && l.src === "landmark" && l.e !== undefined) PLACES.push(["crowd", l.e, l.n!]);
    }
    /** How loud and from which side a thing at a place is heard; `reach`: as far beyond the middle as is half a screen or so many metres, whichever is more. */
    const hear = (kind: string, e: number, n: number, z: number, reach: number, full: number) => {
      const [x, y] = project(e - o[0], n - o[1], z, heading, idx.camera.frame, idx.camera.mpp), dx = x - view.cx, dy = y - view.cy, R = Math.max(half, reach / idx.camera.mpp), far = Math.hypot(dx, dy * 1.6) / R;
      if (far < 1) out.push({ kind, pan: Math.max(-0.85, Math.min(0.85, dx / half)), loud: full * (1 - far) ** 0.8 });
    };
    for (const [kind, e, n] of PLACES) hear(kind, e, n, 300, kind === "bell" ? 1500 : 60, kind === "bell" ? 0.35 + 0.65 * near : 1);
    // trams and trains that move (one at its stop is silent): a car of it where none stood a second ago
    const now = new Set<string>();
    if (veh && vehOn && !off.has("vehicles") && near > 0) for (let i = 0; i < veh.count; i++) {
      const name = models?.[veh.model[i]]?.kind ?? "", kind = name.startsWith("tram") ? "tram" : /^(train|loco|coach|rail)/.test(name) ? "train" : "";
      if (!kind || veh.deep[i]) continue;
      const e = veh.inst[i * 4], n = veh.inst[i * 4 + 1], key = `${Math.round(e * 2)},${Math.round(n * 2)}`;
      now.add(key);
      if (!was.has(key)) hear(kind, e + o[0], n + o[1], veh.inst[i * 4 + 2], kind === "train" ? 300 : 80, near);
    }
    was = now;
    for (const p of planes?.now ?? []) hear("plane", p.e, p.n, Math.min(p.z, 400), 2500, Math.max(0.15, 1 - (p.z - 376) / 1800));
    return out;
  };
  const hearScene = () => {
    if (!amb.on) return;
    const n = { water: 0, trees: 0, streets: 0, green: 0 }, N = 6 * 4;
    for (let i = 0; i < 6; i++) for (let j = 0; j < 4; j++) {
      const mx = view.cx + ((i + 0.5) / 6 - 0.5) * comp.W / view.scale, my = view.cy + ((j + 0.5) / 4 - 0.5) * comp.H / view.scale;
      const w = whatAt(mx, my);
      if (w === "water") n.water++;
      else if (w === "tree") { n.trees++; n.green++; }
      else if (w.startsWith("road")) n.streets++;
      else if (w === "ground") n.green++;
    }
    const w = off.has("weather") ? null : st.weather;
    const scene = { pxPerM: view.scale / dpr / idx.camera.mpp, hour: st.hour, el: st.el, month: now().getMonth() + 1,
      wind: w ? Math.hypot(w.wind[0], w.wind[1]) : 1.5, rain: w ? w.rain : 0, traffic: busyAt(st.hour),
      share: { water: n.water / N, trees: n.trees / N, streets: n.streets / N, green: n.green / N } };
    if (made) made.update(scene);
    else rec!.update({ ...scene, storm: w?.kind === "storm", snow: !!st.snow && (w?.snowfall ?? 0) > 0, from: sources() });
  };
  hooks.sources = sources;
  window.setInterval(hearScene, 1000);
  // ------------------------------------------------------------------ navigation
  let drag: { x: number; y: number } | null = null;
  // (the three.js viewer's turning and tilting: set where the turning is, below)
  let turnStart: (e: PointerEvent) => boolean = () => false, turning2 = () => false;
  let twist: ((radians: number, dy: number) => void) | null = null, two = { a: 0, y: 0 };
  const pointers = new Map<number, { x: number; y: number }>();
  let pinch = 0;
  canvas.addEventListener("pointerdown", (e) => {
    if (turning) return;
    if (params.review && (e.altKey || e.ctrlKey || e.button === 2)) { if (e.altKey) askNote(e.clientX, e.clientY); return; }   // a note, not a drag
    if (turnStart(e)) return;
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    drag = { x: e.clientX, y: e.clientY };
    if (pointers.size === 2) {
      const [a, b] = [...pointers.values()];
      pinch = Math.hypot(a.x - b.x, a.y - b.y);
      two = { a: Math.atan2(b.y - a.y, b.x - a.x), y: (a.y + b.y) / 2 };
    }
  });
  canvas.addEventListener("pointermove", (e) => {
    if (pointers.has(e.pointerId)) pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pointers.size === 2) {
      const [a, b] = [...pointers.values()];
      const d = Math.hypot(a.x - b.x, a.y - b.y);
      if (pinch > 0) zoomAt((a.x + b.x) / 2, (a.y + b.y) / 2, d / pinch);
      const squeeze = Math.abs(d - pinch);
      pinch = d;
      if (twist) {
        const an = Math.atan2(b.y - a.y, b.x - a.x), y = (a.y + b.y) / 2, da = Math.atan2(Math.sin(an - two.a), Math.cos(an - two.a));
        const dy = Math.abs(y - two.y) > 1.5 * squeeze ? y - two.y : 0;             // (a pinch that wanders is no tilt)
        if (Math.abs(da) > 0.004 || Math.abs(dy) > 1) { twist(da, dy); two = { a: an, y }; }
      }
      return;
    }
    if (drag) {
      view.cx -= (e.clientX - drag.x) * dpr / view.scale; view.cy -= (e.clientY - drag.y) * dpr / view.scale;
      drag = { x: e.clientX, y: e.clientY };
      dirty = true;
    } else if (!turning2()) hover(e.clientX, e.clientY);
  });
  // a tap (a press that hardly moved, let go soon) on a landmark opens its box (infobox.ts)
  let downAt: { x: number; y: number; t: number; one: boolean } | null = null;
  canvas.addEventListener("pointerdown", (e) => { downAt = { x: e.clientX, y: e.clientY, t: performance.now(), one: pointers.size <= 1 }; });
  canvas.addEventListener("pointerup", (e) => {
    if (downAt && downAt.one && Math.hypot(e.clientX - downAt.x, e.clientY - downAt.y) < 6 && performance.now() - downAt.t < 500) tapAt(e.clientX, e.clientY);
    downAt = null;
  });
  const end = (e: PointerEvent) => { pointers.delete(e.pointerId); if (!pointers.size) drag = null; pinch = 0; };
  canvas.addEventListener("pointerup", end);
  canvas.addEventListener("pointercancel", end);
  const zoomAt = (x: number, y: number, k: number) => {
    const r = canvas.getBoundingClientRect();
    const sx = (x - r.left) * dpr, sy = (y - r.top) * dpr;
    const mx = view.cx + (sx - comp.W / 2) / view.scale, my = view.cy + (sy - comp.H / 2) / view.scale;
    view.scale = Math.max(0.01, Math.min(8, view.scale * k));
    view.cx = mx - (sx - comp.W / 2) / view.scale; view.cy = my - (sy - comp.H / 2) / view.scale;
    dirty = true;
  };
  canvas.addEventListener("wheel", (e) => { e.preventDefault(); zoomAt(e.clientX, e.clientY, Math.exp(-e.deltaY * 0.0015)); }, { passive: false });
  window.addEventListener("resize", () => {
    if (sharp) { sharp.still = still(); view.scale *= sharp.still / dpr; dpr = sharp.still; world!.fine = 1; }
    size(); dirty = true;
  });
  // hover: what is under the pointer (layer 8 ids)
  const toMap = (x: number, y: number): [number, number] => {
    const r = canvas.getBoundingClientRect();
    return [view.cx + ((x - r.left) * dpr - comp.W / 2) / view.scale, view.cy + ((y - r.top) * dpr - comp.H / 2) / view.scale];
  };
  /** What the map has at a map pixel: "wall", "road: Rue Large", a cut-open landmark's name; "" where nothing is known. */
  const whatAt = (mx: number, my: number): string => {
    const b = bufferAt(mx, my, comp.level(view));
    if (!b || !b.id) return "";
    const cls = b.id & 255, obj = b.id >>> 8;
    const cutHere = cutOn.find((n) => idx.cutaways!.landmarks[n].replaces_index.includes(obj));
    if (cutHere && BUILDING_CLASSES.has(cls) && !off.has("buildings")) return `${idx.cutaways!.landmarks[cutHere].name}, cut open`;
    const names: Record<number, string> = { 1: "ground", 2: "wall", 3: "water", 4: "road", 5: "railway", 6: "tram line", 7: "path",
      8: "steps", 9: "bridge", 10: "tunnel portal", 11: "building", 12: "window", 13: "door", 14: "shop front", 15: "bridge",
      16: "viaduct pier", 17: "viaduct arch", 18: "tree", 19: "tree", 20: "parapet", 21: "lift", 22: "building", 23: "roof" };
    let text = names[cls] ?? "";
    if ((cls >= 4 && cls <= 9) && veh) {
      const e = (veh as Vehicles).data.edges[obj - 1];
      const road = (veh as Vehicles).roadById.get(obj - 1);
      text += road?.n ? `: ${road.n}` : e ? ` (${e.id})` : "";
    }
    return text;
  };
  hooks.whatAt = whatAt;
  const hover = (x: number, y: number) => {
    let text = whatAt(...toMap(x, y));
    if (!params.owner) text = /^[a-z ]+: (.+)$/.exec(text)?.[1] ?? "";          // (a visitor is told a street's name, not what a thing is made of)
    tipEl.textContent = text;
    tipEl.style.display = text ? "block" : "none";
    tipEl.style.left = `${x + 12}px`; tipEl.style.top = `${y + 12}px`;
  };
  // ------------------------------------------------------------------ the panel
  const panel = document.getElementById("panel") as HTMLDivElement;
  if (!params.ui) panel.style.display = "none";
  const hourIn = document.getElementById("hour") as HTMLInputElement;
  const hourOut = document.getElementById("hourOut") as HTMLSpanElement;
  const showHour = () => { const h = st.hour; hourOut.textContent = `${String(Math.floor(h)).padStart(2, "0")}:${String(Math.floor((h % 1) * 60)).padStart(2, "0")}`; };
  hourIn.value = String(st.hour);
  showHour();
  hourIn.addEventListener("input", () => { hourOverride = +hourIn.value; updateSun(); showHour(); dirty = true; });
  const seasonIn = document.getElementById("season") as HTMLSelectElement;
  seasonIn.value = season ?? "auto";
  seasonIn.addEventListener("change", () => { season = seasonIn.value === "auto" ? null : seasonIn.value as Season; updateSun(); dirty = true; });
  // the events: those of the date, or one picked (the map then takes its season and its hour)
  const eventRow = document.getElementById("eventRow") as HTMLDivElement;
  const eventIn = document.getElementById("event") as HTMLSelectElement;
  const eventOut = document.getElementById("eventOut") as HTMLElement;
  eventsChanged = () => {
    if (!events.length) return;
    eventRow.hidden = false;
    if (eventIn.options.length === 1) for (const e of events) eventIn.add(new Option(e.name, e.id));
    eventIn.value = pickedEvent ?? "";
    const on = (hooks.events as string[] | undefined) ?? [];
    eventOut.textContent = pickedEvent ? "" : on.length ? events.filter((e) => on.includes(e.id)).map((e) => e.name).join(", ") : "none today";
  };
  eventIn.addEventListener("change", () => {
    pickedEvent = eventIn.value || null;
    const e = events.find((x) => x.id === pickedEvent);
    if (e?.season) { season = e.season as Season; seasonIn.value = season; }
    if (e && e.hour !== null) { hourOverride = e.hour; hourIn.value = String(e.hour); }
    updateSun(); showHour(); dirty = true;
  });
  eventsChanged();
  // review notes are behind ?review: a link to this view with it
  const reviewRow = document.getElementById("reviewRow") as HTMLDivElement;
  reviewRow.hidden = params.review;
  (document.getElementById("reviewLink") as HTMLAnchorElement).addEventListener("click", (ev) => {
    ev.preventDefault();
    const u = new URL(location.href);
    u.searchParams.set("review", "");
    location.href = u.toString().replace("review=", "review");
  });
  // the weather switch: live, or one of the kinds; the live reading beside it
  const weatherIn = document.getElementById("weather") as HTMLSelectElement;
  const weatherOut = document.getElementById("weatherOut") as HTMLElement;
  for (const k of KINDS) weatherIn.add(new Option(k, k));
  weatherIn.value = weatherPick;
  weatherShown = () => {
    weatherOut.textContent = weatherPick !== "live" ? "" : !mayAsk || params.date !== null ? "(today only)" : liveWeather ? `now: ${liveWeather.label}` : "…";
  };
  weatherShown();
  weatherIn.addEventListener("change", () => {
    weatherPick = weatherIn.value as WeatherKind | "live";
    const u = new URL(location.href);
    if (weatherPick === "live") u.searchParams.delete("weather"); else u.searchParams.set("weather", weatherPick);
    history.replaceState(null, "", u.pathname + u.search.replace(/=(?=&|$)/g, "") + u.hash);
    updateSun(); dirty = true;
  });
  const askWeather = async () => {
    if (!mayAsk) return;
    const w = await live();
    if (w) { liveWeather = w; updateSun(); dirty = true; }
    else weatherShown();
  };
  askWeather();
  setInterval(askWeather, LIVE_MS);
  hooks.setWeather = (k: WeatherKind | "live", w?: Weather) => { weatherPick = k; if (w) liveWeather = w; weatherIn.value = k; updateSun(); dirty = true; };
  const snowIn = document.getElementById("snow") as HTMLInputElement;
  snowIn.checked = st.snow;
  snowShown = (on) => { snowIn.checked = on; };
  snowIn.addEventListener("change", () => { snowPicked = snowIn.checked; st.snow = snowIn.checked; dirty = true; });
  const toggles = document.getElementById("toggles") as HTMLDivElement;
  const names = [...Object.keys(LAYER_ID), "light", "night", "seasons", "weather", "vehicles", "events", "works", "monuments", "street", "style", "look", "labels", "birds", "wind", ...(world?.softFocus ? ["focus"] : [])];
  if (xrayCan && idx.tunnels!.casemates) names.push("casemates");
  for (const n of names) {
    const lab = document.createElement("label");
    const box = lab.appendChild(document.createElement("input"));
    box.type = "checkbox"; box.dataset.l = n; box.checked = !off.has(n);
    lab.append(` ${n}`);
    toggles.appendChild(lab);
  }
  // tunnel view: the button, and X held
  const xrayBtn = document.getElementById("xray") as HTMLButtonElement;
  const showXray = () => { xrayBtn.setAttribute("aria-pressed", String(xrayOn)); };
  if (!xrayCan) (document.getElementById("xrayRow") as HTMLDivElement).style.display = "none";
  showXray();
  xrayBtn.addEventListener("click", () => {
    xrayOn = !xrayOn;
    setXray(); showXray();
    const u = new URL(location.href);                 // the state is in the address, so the view can be repeated
    if (xrayOn) u.searchParams.set("xray", ""); else u.searchParams.delete("xray");
    history.replaceState(null, "", u.pathname + u.search.replace(/=(?=&|$)/g, "") + u.hash);
  });
  // cutaways: the button turns all of them on or off; the address keeps the choice (?cutaway, ?cutaway=a,b)
  const cutBtn = document.getElementById("cutaway") as HTMLButtonElement;
  if (!cutNames.length) (document.getElementById("cutawayRow") as HTMLDivElement).style.display = "none";
  showCutaway = () => { cutBtn.setAttribute("aria-pressed", String(cutOn.length > 0)); };
  showCutaway();
  cutBtn.addEventListener("click", () => {
    setCutaway(cutOn.length ? [] : cutNames);
    showCutaway();
    const u = new URL(location.href);
    const v = cutawayParam(cutOn, cutNames);
    if (v === null) u.searchParams.delete("cutaway"); else u.searchParams.set("cutaway", v);
    history.replaceState(null, "", u.pathname + u.search.replace(/=(?=&|$)/g, "") + u.hash);
  });
  const typing = (e: KeyboardEvent) => {
    const t = e.target;
    return t instanceof HTMLTextAreaElement || (t instanceof HTMLElement && t.isContentEditable)
      || (t instanceof HTMLInputElement && !["range", "checkbox", "radio", "button"].includes(t.type));
  };
  window.addEventListener("keydown", (e) => {
    if (!params.owner || e.key.toLowerCase() !== "x" || e.repeat || e.ctrlKey || e.metaKey || e.altKey || typing(e)) return;
    xrayHeld = true; setXray();
  });
  window.addEventListener("keyup", (e) => { if (e.key.toLowerCase() === "x" && xrayHeld) { xrayHeld = false; setXray(); } });
  window.addEventListener("blur", () => { if (xrayHeld) { xrayHeld = false; setXray(); } });
  toggles.addEventListener("change", (e) => {
    const t = e.target as HTMLInputElement;
    if (t.checked) off.delete(t.dataset.l!); else off.add(t.dataset.l!);
    offChanged();
  });
  // ------------------------------------------------------------------ turning the map (heading.ts)
  // Four ways to look: each heading a release of its own (h<heading>/ beside the first). A turn keeps the world point
  // at the middle of the screen there, loads the other release's index and lets go of what is drawn for a view (the
  // tiles, labels, windows, the tubes); what the world holds (the shadows' height map, the vehicles, the models, the
  // events) stays. The frame before the turn spins out over the new one as the ground would turn about the middle.
  const turnEl = document.getElementById("turn") as HTMLDivElement;
  const snapEl = document.getElementById("turnSnap") as HTMLCanvasElement;
  const needle = document.getElementById("needle") as HTMLDivElement;
  const turnL = document.getElementById("turnL") as HTMLButtonElement;
  const turnR = document.getElementById("turnR") as HTMLButtonElement;
  let have: number[] = [heading];
  let turning = false;
  // the compass: north on the plan (the ground as if seen from straight above), a quarter turn a heading
  let needleDeg = 45 + 90 * heading;
  if (world) needle.style.transition = "none";              // it follows the hand
  const showNeedle = () => { needle.style.transform = `rotate(${needleDeg}deg)`; visitorSees(); };
  showNeedle();
  const findHeadings = async () => {
    if (world) { have = HEADINGS; hooks.headings = have; turnEl.hidden = !params.ui; return; }
    const got = await Promise.all(HEADINGS.map((h) => h === heading ? Promise.resolve(true)
      : fetch(headingUrl(h, "index.json"), { method: "HEAD" }).then((r) => r.ok, () => false)));
    have = HEADINGS.filter((_, i) => got[i]);
    hooks.headings = have;
    turnEl.hidden = !params.ui || have.length < 2;
  };
  const TURN_MS = 650, TURN_WAIT_MS = 1500;
  const ground = (a: number) => `scaleY(0.5) rotate(${a}deg) scaleY(2)`;     // a turn of the ground, as the screen shows it
  const spin = (dir: number) => new Promise<void>((done) => {
    const T = matchMedia("(prefers-reduced-motion: reduce)").matches || params.nosim ? 0 : (hooks.turnMs as number | undefined) ?? TURN_MS;   // a test may slow it down to look at it
    const s0 = performance.now();
    const step = () => {
      const k = T ? Math.min(1, (performance.now() - s0) / T) : 1;
      const e = k < 0.5 ? 4 * k * k * k : 1 - (-2 * k + 2) ** 3 / 2;
      snapEl.style.transform = ground(dir * 90 * e);
      snapEl.style.opacity = String(1 - e);
      canvas.style.transform = ground(dir * 90 * (e - 1));
      if (k < 1) { requestAnimationFrame(step); return; }
      snapEl.hidden = true; snapEl.style.transform = canvas.style.transform = ""; snapEl.style.opacity = "";
      done();
    };
    requestAnimationFrame(step);
  });
  /** Turn the map a quarter: dir 1 clockwise on the screen (the camera goes round anticlockwise), -1 the other way. */
  const turn = async (dir: 1 | -1) => {
    if (world) return swing(quarterFrom(swinging ? swinging.to : heading, dir), swinging ? swinging.tilt : getTilt());
    const to = nextHeading(heading, dir, have);
    if (turning || to === heading) return;
    turning = true;
    try {
      // the world point at the middle of the screen: the nearest surface's, or, where its depth is not in yet, the
      // point 300 m up (the valley floors are at 230 to 300 m) on the middle's line of sight
      const cam = idx.camera;
      let d = depthAt(view.cx, view.cy, comp.level(view));
      if (d === null || !Number.isFinite(d)) d = ((cam.frame.sy1 - view.cy * cam.mpp) * Math.sqrt(3) / 2 - 300) / 0.5;
      const P = unproject(view.cx, view.cy, d, heading, cam.frame, cam.mpp);
      draw();                                                     // the frame now, kept for the spin
      snapEl.width = canvas.width; snapEl.height = canvas.height;
      snapEl.getContext("2d")!.drawImage(canvas, 0, 0);
      snapEl.hidden = false;
      labelsEl.style.visibility = notesEl.style.visibility = "hidden";
      setHeadingDir(to);
      let next: ReleaseIndex;
      try { next = await fetchJSON<ReleaseIndex>("index.json"); } catch (e) {
        setHeadingDir(heading); snapEl.hidden = true; labelsEl.style.visibility = notesEl.style.visibility = "";
        throw e;
      }
      idx = next; heading = to;
      setPacked(idx.packed);
      comp.setRelease(idx);
      [view.cx, view.cy] = project(P[0], P[1], P[2], to, idx.camera.frame, idx.camera.mpp);
      bufCache.clear(); bufDecoded.clear(); cutDecoded.clear();
      labels = []; labelsFor = "";
      setCutaway(cutOn);
      if (first) {                                                // what the first view's loads had given for the other heading
        loadLabels();
        windowCache.clear();
        windowView = windowKey = "";
        void loadWindows();
        if (tunnels && idx.tunnels) fetchJSON<TunnelsData>(idx.tunnels.file).then((td) => {
          comp.setTunnels(td); tunnels = new TunnelIndex(td);
          if (veh) veh.tunnels = tunnels;
          hooks.tunnels = td; dirty = true;
        });
      }
      hooks.idx = idx;
      needleDeg += dir * 90; showNeedle();
      dirty = true;
      // the new view's tiles first (a while at most), then both frames turn together
      const w0 = performance.now();
      await new Promise<void>((ok) => {
        const wait = () => (comp.missing(view, off, cutOn) === 0 && comp.pending === 0) || performance.now() - w0 > TURN_WAIT_MS
          ? ok() : requestAnimationFrame(wait);
        wait();
      });
      await spin(dir);
    } finally {
      labelsEl.style.visibility = notesEl.style.visibility = "";
      turning = false;
      dirty = true;
    }
  };
  // ------------------------------------------------------------------ the three.js viewer: any heading, any tilt
  /** The world point the map turns about: what is at the middle of the screen, or the ground's height there. */
  let held: [number, number, number] | null = null;
  const pivot = (): [number, number, number] => {
    const cam = idx.camera, [S, C] = tiltSC(), z = world!.midHeight(view);
    if (held) {                         // the point of the turn before, until the map is moved: there and back is the same place
      const [x, y] = project(held[0], held[1], held[2], heading, cam.frame, cam.mpp);
      if (Math.hypot(x - view.cx, y - view.cy) * view.scale < 0.5) return held;
    }
    let d = depthAt(view.cx, view.cy, 0);
    if (d === null || !Number.isFinite(d)) d = ((cam.frame.sy1 - view.cy * cam.mpp) * C - z) / S;
    return held = unproject(view.cx, view.cy, d, heading, cam.frame, cam.mpp);
  };
  /** The camera set to a heading and a tilt, the point P kept at the middle of the screen. */
  const aim = (h: number, tilt: number, P: [number, number, number]) => {
    heading = h;
    world!.aim(h, tilt);
    [view.cx, view.cy] = project(P[0], P[1], P[2], h, idx.camera.frame, idx.camera.mpp);
    needleDeg = 45 + 90 * h; showNeedle();
    showTilt();
    aimLabels();
    dirty = true;
  };
  const tiltIn = document.getElementById("tilt") as HTMLInputElement | null;
  const showTilt = () => { if (tiltIn) { tiltIn.value = String(getTilt()); tiltIn.title = `Tilt: ${Math.round(getTilt())}°`; } };
  /** The next whole quarter turn from a heading, one way or the other. */
  const quarterFrom = (h: number, dir: 1 | -1) => dir > 0 ? Math.floor(h + 1.001) : Math.ceil(h - 1.001);
  let swinging: { to: number; tilt: number; stop: boolean } | null = null;
  /** The camera swung round to a heading and a tilt, about what is at the middle of the screen. */
  const swing = (to: number, tilt: number) => new Promise<void>((done) => {
    if (swinging) swinging.stop = true;
    const S = swinging = { to, tilt: clampTilt(tilt), stop: false }, P = pivot(), h0 = heading, t0_ = getTilt(), s0 = performance.now();
    const T = matchMedia("(prefers-reduced-motion: reduce)").matches || params.nosim ? 0 : (hooks.turnMs as number | undefined) ?? TURN_MS;
    const step = () => {
      if (S.stop) return done();
      const k = T ? Math.min(1, (performance.now() - s0) / T) : 1, e = k < 0.5 ? 4 * k * k * k : 1 - (-2 * k + 2) ** 3 / 2;
      aim(k < 1 ? h0 + (to - h0) * e : wrapHeading(to), k < 1 ? t0_ + (S.tilt - t0_) * e : S.tilt, P);
      if (k < 1) { requestAnimationFrame(step); return; }
      swinging = null;
      done();
    };
    step();
  });
  if (world) {
    hooks.aim = (h: number, tilt: number) => { if (swinging) swinging.stop = true; swinging = null; aim(wrapHeading(h), tilt, pivot()); };
    hooks.tilt = () => getTilt();
    hooks.world = world;
    showTilt();
    tiltIn?.addEventListener("input", () => { if (swinging) swinging.stop = true; swinging = null; aim(heading, +tiltIn.value, pivot()); });
    // the compass: back to how the map is first seen
    document.getElementById("compass")!.addEventListener("click", () => { void swing(heading + shortWay(heading, FIRST.heading), FIRST.tilt); });
    window.addEventListener("keydown", (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey || typing(e)) return;
      const k = e.key.toLowerCase();
      if (k === "r" || k === "f") { const P = pivot(); aim(heading, clampTilt(getTilt() + (k === "r" ? 3 : -3)), P); }
    });
    // the right button, or Shift held: across turns the map, up and down tilts it (in review the right button is a note)
    let hold: { x: number; y: number; h: number; t: number; P: [number, number, number]; id: number } | null = null;
    turnStart = (e) => {
      if (!(e.shiftKey || (e.button === 2 && !params.review))) return false;
      if (swinging) swinging.stop = true;
      swinging = null;
      hold = { x: e.clientX, y: e.clientY, h: heading, t: getTilt(), P: pivot(), id: e.pointerId };
      canvas.setPointerCapture(e.pointerId);
      tipEl.style.display = "none";
      return true;
    };
    canvas.addEventListener("pointermove", (e) => {
      if (!hold || e.pointerId !== hold.id) return;
      aim(wrapHeading(hold.h - (e.clientX - hold.x) / 250), clampTilt(hold.t + (e.clientY - hold.y) * 0.25), hold.P);
    });
    for (const n of ["pointerup", "pointercancel"] as const) canvas.addEventListener(n, () => { hold = null; });
    if (!params.review) canvas.addEventListener("contextmenu", (e) => e.preventDefault());
    turning2 = () => hold !== null;
    // two fingers: turned about each other they turn the map, moved up or down together they tilt it
    twist = (da, dy) => { if (swinging) swinging.stop = true; swinging = null; const P = pivot(); aim(wrapHeading(heading + da / (Math.PI / 2)), clampTilt(getTilt() + dy * 0.2), P); };
  }
  hooks.turn = (dir: 1 | -1) => turn(dir);
  hooks.heading = () => heading;
  // ------------------------------------------------------------------ the visitor's page (visitor/page.ts)
  if (world && params.ui && !params.owner) {
    /** The view carried to a place or a scale: out a little and in again over a long way. Any hand on the map ends it. */
    let flight = 0, zooming: { flight: number; to: number } | null = null;
    for (const n of ["pointerdown", "wheel"] as const) canvas.addEventListener(n, () => { flight++; }, { passive: true });
    const fly = (to: () => [number, number], s1: number, ms?: number) => {
      const mine = ++flight, x0 = view.cx, y0 = view.cy, s0 = view.scale / dpr, [x1, y1] = to(), far = Math.hypot(x1 - x0, y1 - y0) * Math.min(s0, s1) / Math.max(400, comp.W / dpr);
      const T = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : ms ?? Math.min(2400, 700 + 380 * Math.log2(1 + far)), out = Math.min(5, far * 0.45), t0_ = performance.now();
      const step = () => {
        if (mine !== flight) return;
        const k = T ? Math.min(1, (performance.now() - t0_) / T) : 1, e = k < 0.5 ? 4 * k * k * k : 1 - (-2 * k + 2) ** 3 / 2, [x, y] = to();
        view.cx = x0 + (x - x0) * e; view.cy = y0 + (y - y0) * e;
        view.scale = Math.exp(Math.log(s0) + (Math.log(s1) - Math.log(s0)) * e) / (1 + out * Math.sin(Math.PI * k) ** 2) * dpr;
        dirty = true;
        if (k < 1) requestAnimationFrame(step);
      };
      step();
    };
    let found: Promise<Found[]> | null = null;
    const file = (u: string) => fetch(u).then((r) => r.ok ? r.json() : null, () => null);
    const names = () => found ??= (async () => {
      const [{ gather }, places] = await Promise.all([import("./visitor/search.ts"), hooks.extras ? file(headingUrl(0, "x/places.json")) : null]);
      if (!infos && idx.info) infos = await file(headingUrl(0, idx.info.file)) ?? {};
      while (!labels.length) await new Promise((ok) => setTimeout(ok, 200));
      return gather(labels as unknown as Named[], (places ?? []) as PlaceRow[], Object.fromEntries(Object.entries(infos ?? {}).map(([k, v]) => [k, v.local])));
    })();
    const api: Map3 = {
      names,
      forget: () => { chosen = null; labelsFor = ""; dirty = true; },
      go: (f) => {
        chosen = f; labelsFor = "";
        if (infoOpen) closeInfo();
        const card = f.slug && infos?.[f.slug];
        if (card) openInfo(f.slug!);
        const wide = innerWidth > 640, s1 = f.what === "Quarter" ? 0.45 : Math.max(0.9, Math.min(1.4, view.scale / dpr));
        // what the card does not cover is the middle
        const dx = card && wide ? 180 : 0, dy = card && !wide ? innerHeight * 0.22 : 0;
        fly(() => { const [x, y] = project(f.e - idx.camera.origin_en[0], f.n - idx.camera.origin_en[1], f.z, heading, idx.camera.frame, idx.camera.mpp); return [x + dx / s1, y + dy / s1]; }, s1);
      },
      zoom: (k) => {                                     // (a second press counts from where the first is going)
        const from = zooming?.flight === flight ? zooming.to : view.scale / dpr, s = Math.max(0.03, Math.min(4, from * k)), x = view.cx, y = view.cy;
        fly(() => [x, y], s, 260);
        zooming = { flight, to: s };
        setTimeout(() => { if (zooming?.to === s && Math.abs(view.scale / dpr / s - 1) < 1e-3) zooming = null; }, 400);
      },
      turn: (d) => { flight++; void turn(d); },
      north: () => { flight++; void swing(heading + shortWay(heading, FIRST.heading), FIRST.tilt); },
      needle: () => needleDeg,
      hour: () => ({ hour: st.hour, el: st.el, now: hourOverride === null }),
      setHour: (h) => { hourOverride = h; updateSun(); dirty = true; },
      sunAt: (h) => { const d = DAY.format(now()).split("-").map(Number); return sunPosition(luxDate(d[0], d[1], d[2], h)).el; },
      season: () => ({ picked: season, is: st.season as Season }),
      setSeason: (s) => { season = s; keepPicked("season", s); updateSun(); dirty = true; },
      weather: () => ({ picked: weatherPick, is: st.weather?.kind ?? null, temp: weatherPick === "live" ? st.weather?.temp : undefined }),
      setWeather: (w) => { weatherPick = w; keepPicked("weather", w === "live" ? null : w); updateSun(); dirty = true; },
      sound: () => amb.on,
      setSound: async (on) => { if (on) { await amb.start(); hearScene(); } else await amb.stop(); },
      changed: () => {},
    };
    const keepPicked = (name: string, v: string | null) => {
      const u = new URL(location.href);
      if (v === null) u.searchParams.delete(name); else u.searchParams.set(name, v);
      history.replaceState(null, "", u.pathname + u.search.replace(/=(?=&|$)/g, "") + u.hash);
    };
    visitorSees = () => api.changed();
    hooks.visitor = api;
    void import("./visitor/page.ts").then((m) => m.open(api));
  }
  turnL.addEventListener("click", () => { turn(-1); });
  turnR.addEventListener("click", () => { turn(1); });
  window.addEventListener("keydown", (e) => {
    if (e.repeat || e.ctrlKey || e.metaKey || e.altKey || typing(e)) return;
    const k = e.key.toLowerCase();
    if (k === "q") turn(-1); else if (k === "e") turn(1);
  });
  // the other headings are asked for once the first view is drawn, as the overlays are (the map first)
  const headingsAfterFirst = () => { if (first) findHeadings(); else setTimeout(headingsAfterFirst, 250); };
  headingsAfterFirst();
  // ------------------------------------------------------------------ review notes (?review, notes.ts)
  let askNote = (_x: number, _y: number) => {};
  if (params.review) {
    const KEY = "v2.notes";
    const page = location.origin + location.pathname;
    const boxEl = document.getElementById("noteBox") as HTMLFormElement;
    const textIn = document.getElementById("noteText") as HTMLInputElement;
    const listEl = document.getElementById("noteList") as HTMLOListElement;
    const outEl = document.getElementById("noteOut") as HTMLTextAreaElement;
    const saidEl = document.getElementById("noteSaid") as HTMLSpanElement;
    const copyBtn = document.getElementById("noteCopy") as HTMLButtonElement;
    const clearBtn = document.getElementById("noteClear") as HTMLButtonElement;
    (document.getElementById("review") as HTMLDivElement).hidden = false;
    let notes: Note[] = [];
    try { notes = parseNotes(localStorage.getItem(KEY)); } catch { /* no storage: the notes live until the page closes */ }
    let at: [number, number] | null = null;                       // the map pixel the open box is for
    const say = (t: string) => { saidEl.textContent = t; };
    const keep = () => {
      const json = JSON.stringify(notes);
      try { localStorage.setItem(KEY, json); } catch { /* as above */ }
      fetch("/notes", { method: "POST", headers: { "Content-Type": "application/json" }, body: json })   // the dev server's copy
        .then((r) => say(r.ok ? "saved" : ""), () => say(""));
    };
    const show = () => {
      copyBtn.disabled = clearBtn.disabled = notes.length === 0;
      clearBtn.textContent = "Clear all";
      listEl.replaceChildren(...notes.map((n, i) => {
        const li = document.createElement("li");
        const go = li.appendChild(document.createElement("button"));
        go.type = "button"; go.className = "go"; go.textContent = n.text; go.title = "Go to this place";
        go.addEventListener("click", () => {
          if (world) aim(n.heading ?? 0, n.tilt ?? FIRST.tilt, [0, 0, 0]);       // seen as it was
          view.cx = n.x; view.cy = n.y; view.scale = n.z * dpr; dirty = true;
        });
        const del = li.appendChild(document.createElement("button"));
        del.type = "button"; del.className = "del"; del.textContent = "×"; del.title = "Remove this note";
        del.setAttribute("aria-label", `Remove note ${i + 1}`);
        del.addEventListener("click", () => { notes.splice(i, 1); keep(); show(); });
        return li;
      }));
      placeNotes();                                               // the pins now, not at the next frame
      dirty = true;
    };
    placeNotes = () => {
      notesEl.replaceChildren(...notes.map((n, i) => {
        const d = document.createElement("div");
        d.className = "note"; d.textContent = String(i + 1); d.title = n.text;
        const [x, y] = world && n.at ? project(...n.at, heading, idx.camera.frame, idx.camera.mpp) : [n.x, n.y];
        d.style.left = `${(x - view.cx) * view.scale / dpr + comp.W / dpr / 2}px`;
        d.style.top = `${(y - view.cy) * view.scale / dpr + comp.H / dpr / 2}px`;
        return d;
      }));
    };
    const closeBox = () => { boxEl.hidden = true; at = null; };
    /** The three.js viewer: where in the world a note's place is, and the tilt it is seen at. */
    const placeOf = (m: [number, number]) => {
      const d = depthAt(m[0], m[1], 0), c = idx.camera;
      return { ...(getTilt() !== 30 ? { tilt: +getTilt().toFixed(1) } : {}),
        ...(d !== null && Number.isFinite(d) ? { at: unproject(m[0], m[1], d, heading, c.frame, c.mpp).map((v) => +v.toFixed(2)) as [number, number, number] } : {}) };
    };
    askNote = (x, y) => {
      at = toMap(x, y);
      boxEl.hidden = false;
      boxEl.style.left = `${Math.min(x + 10, window.innerWidth - 300)}px`; boxEl.style.top = `${Math.min(y + 10, window.innerHeight - 70)}px`;
      textIn.value = "";
      tipEl.style.display = "none";
      setTimeout(() => textIn.focus(), 0);
    };
    canvas.addEventListener("contextmenu", (e) => { e.preventDefault(); askNote(e.clientX, e.clientY); });
    boxEl.addEventListener("submit", (e) => {
      e.preventDefault();
      const text = textIn.value.trim();
      if (at && text) {
        const d = params.date;
        notes.push({ x: Math.round(at[0]), y: Math.round(at[1]), z: +(view.scale / dpr).toFixed(3), hour: +st.hour.toFixed(2),
          date: d ? `${d.y}-${String(d.m).padStart(2, "0")}-${String(d.d).padStart(2, "0")}` : null, what: whatAt(at[0], at[1]), text,
          ...(heading ? { heading: world ? wrapHeading(heading) : heading } : {}), ...(world ? placeOf(at) : {}) });
        keep(); show();
      }
      closeBox();
    });
    window.addEventListener("keydown", (e) => { if (e.key === "Escape" && !boxEl.hidden) closeBox(); });
    canvas.addEventListener("pointerdown", (e) => { if (!e.altKey && !e.ctrlKey && e.button !== 2) closeBox(); });
    copyBtn.addEventListener("click", () => {
      const text = notesText(notes, page);
      const byHand = () => { outEl.hidden = false; outEl.value = text; outEl.select(); say("select all and copy"); };
      if (navigator.clipboard) navigator.clipboard.writeText(text).then(() => say(`copied ${notes.length}`), byHand); else byHand();
    });
    clearBtn.addEventListener("click", () => {                    // asked twice: the notes cannot be brought back
      if (clearBtn.textContent === "Clear all") { clearBtn.textContent = "Really clear?"; setTimeout(() => { clearBtn.textContent = "Clear all"; }, 3000); return; }
      notes = []; outEl.hidden = true; keep(); show();
    });
    hooks.notes = () => notes;
    hooks.noteLink = (i: number) => noteLink(page, notes[i]);
    show();
  }
  void inflate; void undelta;
}

export function failed(e: unknown) {
  document.getElementById("curtain")?.remove();
  const pre = document.body.appendChild(document.createElement("pre"));
  pre.className = "err";
  pre.textContent = String((e as Error)?.stack ?? e);
  hooks.error = String(e);
}
if (!WORLD) main().catch(failed);           // three.html starts it with its own compositor (three/main.ts)
