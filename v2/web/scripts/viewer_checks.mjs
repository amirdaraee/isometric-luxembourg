// The viewer's part of gate G1 (called by v2/checks/g1_checks.py check_viewer, with a dev server running):
//   node scripts/viewer_checks.mjs <base url> <out folder>
// Writes <out>/viewer.json and the shadow masks the Python side compares with its reference (shadow_<name>.bin:
// one byte per pixel, 255 lit, 0 in shadow; with shadow_<name>.json: the view, the hour and the date).
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { open, settle } from "./shot.mjs";

const [base, out] = process.argv.slice(2);
const W = 1024, H = 768;
const DATE = "2026-06-21";
const res = { errors: [], layer_off: {}, speed: {} };

const { browser, page, errors } = await open(base, W, H);

async function go(q, opts = {}) {
  await page.goto(base + "?noui&" + q);
  await settle(page, opts);
}
const pixels = () => page.evaluate(() => {
  const c = document.getElementById("map");
  const gl = c.getContext("webgl2");
  const a = new Uint8Array(c.width * c.height * 4);
  gl.readPixels(0, 0, c.width, c.height, gl.RGBA, gl.UNSIGNED_BYTE, a);
  return Array.from(a);
});

// ---------------------------------------------------------------- speed
{
  const ctx2 = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
  const p2 = await ctx2.newPage();
  await p2.goto(base + "?noui");
  await settle(p2, { vehicles: false, shadows: false });
  res.speed.first_view_cold_s = (await p2.evaluate(() => window.__v2.firstViewMs)) / 1000;
  await p2.reload();
  await settle(p2, { vehicles: true, shadows: true });
  res.speed.first_view_warm_s = (await p2.evaluate(() => window.__v2.firstViewMs)) / 1000;
  const pan = async (scale) => p2.evaluate(async (scale) => {
    const v = window.__v2;
    const [x0, y0, x1, y1] = v.idx.extent_px;
    v.setView((x0 + x1) / 2, (y0 + y1) / 2, scale);
    await new Promise((r) => setTimeout(r, 1500));
    let frames = 0;
    const t0 = performance.now();
    await new Promise((resolve) => {
      const step = () => {
        const t = performance.now() - t0;
        v.setView((x0 + x1) / 2 + Math.sin(t / 700) * 600, (y0 + y1) / 2 + Math.cos(t / 900) * 300, scale);
        frames++;
        if (t < 4000) requestAnimationFrame(step); else resolve();
      };
      requestAnimationFrame(step);
    });
    const fps = frames / ((performance.now() - t0) / 1000);
    // GPU time of one full frame (all passes), blocking
    const gl = document.getElementById("map").getContext("webgl2");
    const ts = [];
    for (let i = 0; i < 20; i++) { const a = performance.now(); v.renderNow(); gl.finish(); ts.push(performance.now() - a); }
    ts.sort((a, b) => a - b);
    return { fps, frame_ms_median: ts[10], tiles_missing: v.missing() };
  }, scale);
  res.speed.pan_whole_area = await pan(0.16);
  res.speed.pan_zoom1 = await pan(1.0);
  res.speed.pan_fps = Math.min(res.speed.pan_whole_area.fps, res.speed.pan_zoom1.fps);
  const cdp = await ctx2.newCDPSession(p2);
  await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
  res.speed.throttled = { cpu_slowdown: 4, pan_zoom1: await pan(1.0) };
  await cdp.send("Emulation.setCPUThrottlingRate", { rate: 1 });
  res.speed.viewport = "1600x1000 CSS px, device pixel ratio 1";
  await ctx2.close();
}
// ---------------------------------------------------------------- a large window (C5)
// A 2552 x 1278 window at two device pixels a pixel asks for some 2,000 files in its first view. A browser refuses
// requests beyond what it will hold (net::ERR_INSUFFICIENT_RESOURCES): the viewer has to load them a few at a time
// (src/loadq.ts) and lose none, or the view keeps holes and never gets its shadows.
{
  const ctx3 = await browser.newContext({ viewport: { width: 2552, height: 1278 }, deviceScaleFactor: 2 });
  const p3 = await ctx3.newPage();
  let requests = 0, failed = 0;
  const failedUrls = [];
  p3.on("request", () => requests++);
  // a HEAD (the turn's look for the other headings, src/main.ts) carries no body, and the browser reports it aborted
  // when its answer did come: it is listed, not counted
  p3.on("requestfailed", (r) => { if (r.method() !== "HEAD") failed++; if (failedUrls.length < 10) failedUrls.push(`${r.method()} ${r.url().replace(base, "")}: ${r.failure()?.errorText}`); });
  await p3.goto(base + `?noui&nosim&x=62900&y=33750&z=0.5&hour=13&date=${DATE}`);
  let timed_out = false;
  try {
    await p3.waitForFunction(() => window.__v2 && (window.__v2.error || (window.__v2.shadowsReady && window.__v2.missing() === 0
      && window.__v2.headings !== undefined)),                     // and the turn's look for the other headings done
      null, { timeout: 120000 });
  } catch { timed_out = true; }
  res.large = await p3.evaluate(() => {
    const v = window.__v2;
    let tiles = 0, waiting = 0;
    for (const t of v.comp.tiles.values()) { tiles++; if (!t.ready) waiting++; }
    return { tiles, tiles_waiting: waiting, view_tiles_missing: v.missing(), shadows: !!v.shadowsReady,
      first_view_s: v.firstViewMs ? v.firstViewMs / 1000 : null, error: v.error ?? null };
  });
  Object.assign(res.large, { requests, requests_failed: failed, failed_urls: failedUrls, timed_out, viewport: "2552x1278 CSS px, device pixel ratio 2" });
  await ctx3.close();
}
// ---------------------------------------------------------------- a laptop's screen (C7 to C10)
// 1440 x 900 at two device pixels a pixel, one map pixel to two of the screen's: 2880 x 1800 pixels, the fine build
// pixel for pixel. The owner found this view slow and heavy (30 Nov 2026): it asked for 642 files and 66 MB, and a
// frame cost 31 ms because every pixel's shadow was marched again every frame. Measured here: what the first view
// asks for; a frame's cost with the GPU's work counted (a pixel read back waits for it); the kept shadows against
// marching every pixel; the merged set's frame against the layers' own.
{
  const ctx5 = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  const p7 = await ctx5.newPage();
  const tiles = [], bodies = [];
  p7.on("response", (r) => {
    const m = new URL(r.url()).pathname.match(/\/data\/(\w+)\/(\d+)\/[-\d]+_[-\d]+\.\w+\.\w+$/);
    if (m && r.ok()) bodies.push(r.body().then((b) => tiles.push({ layer: m[1], zoom: +m[2], bytes: b.length }), () => {}));
  });
  await p7.goto(base + `?noui&nosim&x=63700&y=32300&z=1&hour=13&date=${DATE}`);
  await settle(p7);
  await Promise.all(bodies);
  const first = { files: tiles.length, mb: tiles.reduce((a, f) => a + f.bytes, 0) / 1e6, layers: [...new Set(tiles.map((f) => f.layer))].sort(),
    first_view_s: (await p7.evaluate(() => window.__v2.firstViewMs)) / 1000 };
  const measured = await p7.evaluate(async () => {
    const v = window.__v2, c = v.comp, gl = c.gl, W = c.W, H = c.H;
    const wait = (ms) => new Promise((r) => setTimeout(r, ms));
    const whole = async () => { v.renderNow(); await wait(50); while (v.missing() > 0) await wait(100); await wait(200); };
    const grab = () => {
      v.renderNow(); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      const b = new Uint8Array(W * H * 4); gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, b); return b;
    };
    const differ = (a, b) => { let n = 0; for (let i = 0; i < a.length; i += 4) if (a[i] !== b[i] || a[i + 1] !== b[i + 1] || a[i + 2] !== b[i + 2]) n++; return n; };
    const one = new Uint8Array(4);
    const cost = (move) => {                      // the middle of 21 frames (ms), each waited for
      const ts = [];
      for (let i = 1; i <= 21; i++) {
        if (move) move(i);
        const t = performance.now();
        v.renderNow(); gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, one);
        ts.push(performance.now() - t);
      }
      return ts.sort((a, b) => a - b)[10];
    };
    const marched = (f) => { c.keepShadows = false; const r = f(); c.keepShadows = true; grab(); return r; };
    const x0 = v.view.cx, y0 = v.view.cy, s0 = v.view.scale;
    const R = { pixels: W * H, level: c.level(v.view), tiles_mb: 0, kept: {}, frame_ms: {}, merged: {} };
    // the frame's cost, and the kept shadows against marching every pixel
    cost(null);                                   // the first frames after a load still take in what arrived last
    R.frame_ms.rest = cost(null);
    R.frame_ms.rest_marched = marched(() => cost(null));
    R.kept.rest = differ(grab(), marched(grab));
    R.frame_ms.drag = cost((i) => v.setView(x0 + i * 17 / s0, y0 + i * 9 / s0, s0));        // 17 and 9 screen pixels a frame
    await whole();
    R.kept.drag = differ(grab(), marched(grab));
    R.frame_ms.zoom = cost((i) => v.setView(v.view.cx, v.view.cy, s0 * (1 + i * 0.01)));
    R.kept.zoom_moving = differ(grab(), marched(grab));
    await whole(); await wait(400);
    R.kept.zoom_rested = differ(grab(), marched(grab));
    R.tiles_mb = c.stats.tilesMB;
    // the merged set's frame against the layers' own, pixel for pixel
    v.setView(x0, y0, s0);
    for (const debug of ["", "depth", "normal", "layer", "shadow", "albedo"]) {
      v.setDebug(debug);
      v.setOff([]); await whole(); const a = grab();
      v.setOff(["merged"]); await whole(); const b = grab();
      R.merged[debug || "frame"] = differ(a, b);
    }
    return R;
  });
  res.laptop = { viewport: "1440x900 CSS px, device pixel ratio 2", first, ...measured };
  await ctx5.close();
}
// ---------------------------------------------------------------- models and events (C11 to C14)
// Vehicles are drawn as their models (a model's glass and lamps have classes of their own; a box had none). An
// event's objects stand on its square on a day of its rule or when it is picked, and with ?off=events, or on a
// day of no event, the frame is the map's own: an event is objects, never a change to the tiles.
{
  const pick = (a, f) => { let n = 0; for (let k = 0; k < a.length; k += 4) if (f(a[k], a[k + 1], a[k + 2])) n++; return n; };
  // the object of an event nearest the middle of them all, in map pixels (the camera of v2/config/camera.py). Not
  // the middle itself: the three stages of the Blues'n Jazz Rallye stand in three places, and between them is none
  const spot = (id) => page.evaluate((id) => {
    const v = window.__v2, c = v.idx.camera, e = v.eventList.find((x) => x.id === id);
    if (!e || !e.objects.length) return null;
    const R2 = Math.SQRT1_2, S30 = 0.5, C30 = Math.sqrt(3) / 2;
    const at = e.objects.map((o) => {
      const le = o[1] - c.origin_en[0], ln = o[2] - c.origin_en[1];
      return [((le + ln) * R2 - c.frame.sx0) / c.mpp, (c.frame.sy1 - ((ln - le) * R2 * S30 + o[3] * C30)) / c.mpp];
    });
    const x = at.reduce((a, p) => a + p[0], 0) / at.length, y = at.reduce((a, p) => a + p[1], 0) / at.length;
    const near = at.reduce((a, p) => (Math.hypot(p[0] - x, p[1] - y) < Math.hypot(a[0] - x, a[1] - y) ? p : a));
    return [near[0], near[1], e.objects.length];
  }, id);
  await go(`hour=13&date=${DATE}&simtime=600&debug=layer`, { vehicles: true });
  res.models = {
    list: await page.evaluate(() => (window.__v2.models ?? []).map((m) => m.kind)),
    vehicle_pixels: 0, vehicle_part_pixels: 0, events: {}, off_differs: null, other_day_differs: null,
  };
  {
    const a = await pixels();
    res.models.vehicle_pixels = pick(a, (r, g, b) => r === 255 && b === 0);
    res.models.vehicle_part_pixels = pick(a, (r, g, b) => r === 255 && b === 0 && g > 0);
  }
  const ids = await page.evaluate(() => (window.__v2.eventList ?? []).map((e) => e.id));
  // an event of lights only (fireworks, a procession's torches): where and when they are, in map pixels and hours
  const lit = (id) => page.evaluate((id) => {
    const v = window.__v2, c = v.idx.camera, e = v.eventList.find((x) => x.id === id);
    const R2 = Math.SQRT1_2, S30 = 0.5, C30 = Math.sqrt(3) / 2;
    const px = (E, N, z) => { const le = E - c.origin_en[0], ln = N - c.origin_en[1];
      return [((le + ln) * R2 - c.frame.sx0) / c.mpp, (c.frame.sy1 - ((ln - le) * R2 * S30 + z * C30)) / c.mpp]; };
    if (e.fireworks) { const f = e.fireworks; return [...px(f.e, f.n, f.z + (f.burst_m[0] + f.burst_m[1]) / 2), f.from_hour + 6 / 3600, 0.4]; }
    if (e.torches) { const t = e.torches, p = t.route[Math.min(20, t.route.length - 1)]; return [...px(p[0], p[1], p[2]), t.from_hour + 90 / 3600, 1.5]; }
    return null;
  }, id);
  res.models.lights = {};
  for (const id of ids) {
    const at = await spot(id);
    if (!at) {
      const w = await lit(id);
      if (!w) { res.models.lights[id] = 0; continue; }
      const q = `nosim&hour=${w[2].toFixed(5)}&date=${DATE}&x=${w[0].toFixed(0)}&y=${w[1].toFixed(0)}&z=${w[3]}&event=${id}`;
      await go(q, { vehicles: false });
      const a = await pixels();
      await go(`${q}&off=events`, { vehicles: false });
      const b = await pixels();
      let d = 0;
      for (let k = 0; k < a.length; k += 4) if (a[k] !== b[k] || a[k + 1] !== b[k + 1] || a[k + 2] !== b[k + 2]) d++;
      res.models.lights[id] = d;
      continue;
    }
    const q = `nosim&hour=13&date=${DATE}&x=${at[0].toFixed(0)}&y=${at[1].toFixed(0)}&z=1`;
    // the lamps and the sites' objects are things of the same pass: off, so that what is counted is the event's
    await go(`${q}&event=${id}&off=lamps,works,monuments&debug=layer`, { vehicles: false });
    const on = pick(await pixels(), (r, g, b) => b === 255);
    await go(`${q}&event=${id}&off=events,lamps,works,monuments&debug=layer`, { vehicles: false });
    const off = pick(await pixels(), (r, g, b) => b === 255);
    res.models.events[id] = { objects: at[2], pixels: on, pixels_off: off };
  }
  if (ids.length) {
    // the frame with the events switched off, and on a day of no event, against each other: the map's own
    const at = await spot(ids[0]);          // the first event of the list has objects
    const q = `nosim&hour=13&x=${at[0].toFixed(0)}&y=${at[1].toFixed(0)}&z=1`;
    await go(`${q}&date=2026-08-12`, { vehicles: false });
    const plain = await pixels();
    res.models.on_a_plain_day = await page.evaluate(() => window.__v2.events ?? []);
    await go(`${q}&date=2026-08-12&event=${ids[0]}&off=events`, { vehicles: false });
    const offed = await pixels();
    let d = 0;
    for (let k = 0; k < plain.length; k += 4) if (plain[k] !== offed[k] || plain[k + 1] !== offed[k + 1] || plain[k + 2] !== offed[k + 2]) d++;
    res.models.off_differs = d;
    await go(`${q}&date=2026-08-12&event=${ids[0]}`, { vehicles: false });
    const with_ = await pixels();
    d = 0;
    for (let k = 0; k < plain.length; k += 4) if (plain[k] !== with_[k] || plain[k + 1] !== with_[k + 1] || plain[k + 2] !== with_[k + 2]) d++;
    res.models.event_changes = d;
    // by the date alone: a day of the first event's rule
    await go(`${q}&date=2026-12-05&off=lamps,works,monuments&debug=layer`, { vehicles: false });
    res.models.by_date = { on: await page.evaluate(() => window.__v2.events ?? []), pixels: pick(await pixels(), (r, g, b) => b === 255) };
    // C15: an event's objects cast shadows (and a shadow only takes light away): the frame with them against the
    // frame with ?off=cast, at 10:00, the sun to one side
    const lum = (a, k) => a[k] * 0.2126 + a[k + 1] * 0.7152 + a[k + 2] * 0.0722;
    const versus = (a, b) => { let darker = 0, brighter = 0; for (let k = 0; k < a.length; k += 4) { const d = lum(a, k) - lum(b, k); if (d < -2) darker++; else if (d > 2) brighter++; } return { darker, brighter }; };
    const qc = `nosim&hour=10&x=${at[0].toFixed(0)}&y=${at[1].toFixed(0)}&z=1&date=${DATE}&event=${ids[0]}`;
    await go(qc, { vehicles: false });
    const cast = await pixels();
    await go(`${qc}&off=cast`, { vehicles: false });
    res.models.cast = versus(cast, await pixels());
  }
  // C16: at night the lamps light what is round them (and a lamp only gives light): a view with street lamps, with
  // them against ?off=lamplight; and a vehicle's lamps, which every vehicle has
  {
    const lum = (a, k) => a[k] * 0.2126 + a[k + 1] * 0.7152 + a[k + 2] * 0.0722;
    const versus = (a, b) => { let darker = 0, brighter = 0; for (let k = 0; k < a.length; k += 4) { const d = lum(a, k) - lum(b, k); if (d < -2) darker++; else if (d > 2) brighter++; } return { darker, brighter }; };
    const ex = await page.evaluate(() => window.__v2.idx.extent_px);
    const qn = `nosim&hour=23&date=${DATE}&x=${Math.round((ex[0] + ex[2]) / 2)}&y=${Math.round((ex[1] + ex[3]) / 2)}&z=0.6`;
    await go(qn, { vehicles: false });
    const lit = await pixels();
    await go(`${qn}&off=lamplight`, { vehicles: false });
    res.models.lamplight = versus(lit, await pixels());
    // C17: the water moves, and only the water: two frames a second and a half apart at a weir, the vehicles, the
    // birds and the trees' sway off; with ?off=flow the two are the same frame
    const differ = async (q) => {
      await go(q, { vehicles: false });
      await page.waitForTimeout(300);
      const a = await pixels();
      await page.waitForTimeout(1500);
      const b = await pixels();
      let n = 0;
      for (let k = 0; k < a.length; k += 4) if (a[k] !== b[k] || a[k + 1] !== b[k + 1] || a[k + 2] !== b[k + 2]) n++;
      return n;
    };
    if (await page.evaluate(() => !!window.__v2.idx.flow)) {
      const qw = `hour=13&date=${DATE}&x=64080&y=34380&z=1&off=vehicles,birds,wind`;
      res.models.water = { moving: await differ(qw), still: await differ(`${qw},flow`) };
    }
    // C18: what turns, turns (a ride's turning parts, by day: Place de la Constitution's big wheel and roundabouts in
    // December), and the festive bulbs twinkle at dusk; with ?nosim everything stands (the same frame twice)
    if (await page.evaluate(() => (window.__v2.models ?? []).some((m) => (m.turns ?? []).length > 0))) {
      const qr = `date=2026-12-05&x=59056&y=32780&z=1&off=vehicles,flow,lamps`;
      res.models.rides = { turning: await differ(`hour=13&${qr}`), twinkling: await differ(`hour=18.5&${qr}`),
        still: await differ(`nosim&hour=13&${qr}`) + await differ(`nosim&hour=18.5&${qr}`) };
    }
    // (parked cars stand with their lamps off, so they are left out of the count)
    await go(`hour=23&date=${DATE}&simtime=600&off=parked`, { vehicles: true });
    res.models.vehicle_lamps = await page.evaluate(() => { const v = window.__v2.vehicles; let n = 0; for (let i = 0; i < v.count; i++) if (v.lamps[i]) n++; return { vehicles: v.count, with_lamps: n }; });
  }
}
// ---------------------------------------------------------------- review notes and the address (C6)
// ?review: a right-click on a place asks for a note; its pin stands on the place and moves with the map; the notes
// are kept over a reload. The address follows the view, and opened anew gives the same view. Without ?review there
// is none of it.
{
  const ctx4 = await browser.newContext({ viewport: { width: 1200, height: 800 }, deviceScaleFactor: 1 });
  const faults = [];
  const ready = (p) => p.waitForFunction(() => window.__v2 && (window.__v2.error || window.__v2.firstViewMs > 0), null, { timeout: 60000 });
  const pins = (p) => p.$$eval(".note", (els) => els.map((e) => [parseFloat(e.style.left), parseFloat(e.style.top)]));
  const near = (a, x, y) => a && Math.hypot(a[0] - x, a[1] - y) <= 1;
  const q = `nosim&x=62900&y=33750&z=1&hour=13&date=${DATE}`;
  let address = null, note = null;
  try {
    const p4 = await ctx4.newPage();
    await p4.route("**/notes", (r) => r.abort());            // the dev server's copy of the notes is not this check's to write
    await p4.goto(base + "?review&" + q);
    await ready(p4);
    await p4.mouse.click(700, 450, { button: "right" });
    await p4.waitForSelector("#noteBox:not([hidden])", { timeout: 5000 });
    await p4.fill("#noteText", "a note on this place");
    await p4.press("#noteText", "Enter");
    let at = await pins(p4);
    if (at.length !== 1 || !near(at[0], 700, 450)) faults.push(`the pin is not on the place clicked: ${JSON.stringify(at)}`);
    note = (await p4.evaluate(() => window.__v2.notes()))[0] ?? null;
    if (!note || note.x !== 63000 || note.y !== 33800 || note.z !== 1 || note.hour !== 13 || note.date !== DATE)
      faults.push(`the note is not the place, scale, hour and date: ${JSON.stringify(note)}`);
    await p4.mouse.move(600, 400); await p4.mouse.down(); await p4.mouse.move(500, 340, { steps: 4 }); await p4.mouse.up();
    await p4.waitForTimeout(700);
    at = await pins(p4);
    if (!near(at[0], 600, 390)) faults.push(`the pin did not move with the map: ${JSON.stringify(at)}`);
    address = await p4.evaluate(() => location.search);
    const want = `?review&nosim&x=63000&y=33810&z=1&hour=13&date=${DATE}`;
    if (address !== want) faults.push(`the address did not follow the view: ${address}, not ${want}`);
    const p5 = await ctx4.newPage();                          // the address opened anew: the same view, the note kept
    await p5.route("**/notes", (r) => r.abort());
    await p5.goto(base + address);
    await ready(p5);
    const v = await p5.evaluate(() => ({ cx: window.__v2.view.cx, cy: window.__v2.view.cy, scale: window.__v2.view.scale,
      notes: window.__v2.notes().length, link: window.__v2.noteLink(0) }));
    if (v.cx !== 63000 || v.cy !== 33810 || v.scale !== 1) faults.push(`the address opens another view: ${JSON.stringify(v)}`);
    if (v.notes !== 1) faults.push(`the note was not kept: ${v.notes} notes`);
    if (!v.link.endsWith(`?x=63000&y=33800&z=1&hour=13&date=${DATE}&review`)) faults.push(`the note's link: ${v.link}`);
    if (!near((await pins(p5))[0], 600, 390)) faults.push("the kept note's pin is not on its place");
    const p6 = await ctx4.newPage();                          // without ?review: no notes, a right-click asks for none
    await p6.goto(base + "?" + q);
    await ready(p6);
    await p6.mouse.click(700, 450, { button: "right" });
    await p6.waitForTimeout(200);
    const plain = await p6.evaluate(() => ({ panel: document.getElementById("review").hidden, box: document.getElementById("noteBox").hidden,
      pins: document.querySelectorAll(".note").length }));
    if (!plain.panel || !plain.box || plain.pins) faults.push(`notes without ?review: ${JSON.stringify(plain)}`);
  } catch (e) { faults.push(`the check stopped: ${String(e).slice(0, 300)}`); }
  res.notes = { faults, address, note };
  await ctx4.close();
}
res.gpu = await page.evaluate(() => { const gl = document.createElement("canvas").getContext("webgl2");
  const e = gl.getExtension("WEBGL_debug_renderer_info"); return { renderer: e ? gl.getParameter(e.UNMASKED_RENDERER_WEBGL) : "?",
    ua: navigator.userAgent }; });

// ---------------------------------------------------------------- layers off leave no trace (debug=layer: red = layer / 8)
const LAYERS = ["ground", "relief", "water", "transport", "buildings", "structures", "trees"];
await go(`nosim&hour=13&date=${DATE}&z=0.25`, { vehicles: false });
const ext = await page.evaluate(() => window.__v2.idx.extent_px);
const cx = Math.round((ext[0] + ext[2]) / 2), cy = Math.round((ext[1] + ext[3]) / 2);
for (const [i, L] of LAYERS.entries()) {
  await go(`nosim&off=${L},vehicles&debug=layer&hour=13&date=${DATE}&x=${cx}&y=${cy}&z=0.25`, { vehicles: false });
  const px = await pixels();
  const want = Math.round(((i + 1) / 8) * 255);
  let n = 0;
  for (let k = 0; k < px.length; k += 4) if (Math.abs(px[k] - want) <= 1 && px[k + 3] === 255 && !(px[k] === 239 && px[k + 1] === 232)) n++;
  res.layer_off[L] = n;
}

// ---------------------------------------------------------------- shadow masks for the reference (zoom-0 pixels)
const x0 = 62600 - W / 2, y0 = 34400 - H / 2;     // the Grund, Neumuenster and the Rham
async function mask(name, q) {
  await go(`nosim&debug=shadow&date=${DATE}&x=${x0 + W / 2}&y=${y0 + H / 2}&z=1&${q}`, { vehicles: false });
  const px = await pixels();
  const m = new Uint8Array(W * H);
  // readPixels rows go bottom-up
  for (let r = 0; r < H; r++) for (let c = 0; c < W; c++) m[r * W + c] = px[((H - 1 - r) * W + c) * 4];
  writeFileSync(join(out, `shadow_${name}.bin`), m);
  writeFileSync(join(out, `shadow_${name}.json`), JSON.stringify({ x0, y0, W, H, date: DATE, q }));
}
await mask("10", "hour=10");
await mask("16", "hour=16");
await mask("13", "hour=13");
await mask("16_nobuildings", "hour=16&off=buildings");

// ---------------------------------------------------------------- no light by day; seasons only on their masks
async function shot(q) { await go(`nosim&date=${DATE}&x=${x0 + W / 2}&y=${y0 + H / 2}&z=1&${q}`, { vehicles: true }); return pixels(); }
{
  const a = await shot("hour=13"), b = await shot("hour=13&off=night");
  let n = 0;
  for (let k = 0; k < a.length; k++) if (a[k] !== b[k]) n++;
  res.night_by_day = n;
  // the day frame itself, for the look's idempotence (Python side)
  writeFileSync(join(out, "day_13.bin"), Uint8Array.from(a));
  // the light pass alone (no look, labels, vehicles or night) and the surfaces' own colours, for the hue of what is lit
  // to the top (Python side)
  const quiet = async (q) => { await go(`nosim&date=${DATE}&x=${x0 + W / 2}&y=${y0 + H / 2}&z=1&off=look,labels,vehicles,night&${q}`, { vehicles: false }); return pixels(); };
  writeFileSync(join(out, "lit_13.bin"), Uint8Array.from(await quiet("hour=13")));
  writeFileSync(join(out, "albedo_13.bin"), Uint8Array.from(await quiet("hour=13&debug=albedo")));
}
{
  // A season changes the trees, the green ground and what the trees shade, and nothing else. In three parts:
  // the map without its trees (only the green ground changes); summer against autumn, the trees in leaf in both
  // (only the trees and the green ground); and winter, the trees bare: beside its trees the frame is the frame
  // without them (a bare tree casts no shadow), which the first part has already compared with summer's.
  const differs = (a, b, k) => a[k] !== b[k] || a[k + 1] !== b[k + 1] || a[k + 2] !== b[k + 2];
  const code = (a, k) => [Math.round(a[k] / 255 * 8), Math.round(a[k + 1] / 255 * 16)];
  const green = ([layer, kk]) => layer === 1 && kk >= 6 && kk <= 12;
  const tree = ([layer, kk]) => layer === 7 && kk >= 1 && kk <= 4;
  let n = 0, plain;
  {
    const cls = await shot("hour=13&off=trees&debug=layer");
    const s = await shot("hour=13&season=summer&off=trees"), au = await shot("hour=13&season=autumn&off=trees"), wi = await shot("hour=13&season=winter&snow=0&off=trees");
    for (let k = 0; k < s.length; k += 4) if (!green(code(cls, k)) && (differs(au, s, k) || differs(wi, s, k))) n++;
    plain = wi;
  }
  {
    const cls = await shot("hour=13&debug=layer");
    const s = await shot("hour=13&season=summer"), au = await shot("hour=13&season=autumn");
    for (let k = 0; k < s.length; k += 4) { const c = code(cls, k); if (!green(c) && !tree(c) && differs(au, s, k)) n++; }
  }
  res.season_outside = n;
  {
    // the bare trees' own pixels, and the 2 px beside them that the scaling of the tiles to the screen blends
    const cls = await shot("hour=13&season=winter&snow=0&debug=layer"), wi = await shot("hour=13&season=winter&snow=0");
    const cw = await page.evaluate(() => document.getElementById("map").width), ch = cls.length / 4 / cw;
    const near = new Uint8Array(cw * ch);
    let trees = 0;
    for (let y = 0; y < ch; y++) for (let x = 0; x < cw; x++) {
      if (code(cls, (y * cw + x) * 4)[0] !== 7) continue;
      trees++;
      for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) {
        const u = x + dx, v = y + dy;
        if (u >= 0 && v >= 0 && u < cw && v < ch) near[v * cw + u] = 1;
      }
    }
    let beside = 0;
    for (let k = 0; k < wi.length; k += 4) if (!near[k / 4] && differs(wi, plain, k)) beside++;
    res.season_bare = { beside, tree_pixels: trees };
  }
}

// ---------------------------------------------------------------- a low sun (winter's midday): no blotches, no black
{
  // Place Guillaume II at 12:30 on 21 December, the sun 17 degrees up: the light on the ground (the frame over the
  // ground's own colour, by brightness), where the sun reaches it and where it does not. The light pass alone, on
  // ground that is not green (a season changes the green ground's own colour).
  const at = `nosim&snow=0&date=2026-12-21&hour=12.5&x=60721&y=32696&z=1&off=look,labels,vehicles,night,events,works,monuments,lamps,seasons`;
  const frame = async (q) => { await go(at + q, { vehicles: false }); return pixels(); };
  const lit = await frame(""), alb = await frame("&debug=albedo"), sh = await frame("&debug=shadow"), cls = await frame("&debug=layer");
  const lum = (a, k) => (0.2126 * a[k] + 0.7152 * a[k + 1] + 0.0722 * a[k + 2]) / 255;
  const sun = [], shade = [];
  for (let k = 0; k < lit.length; k += 4) {
    const layer = Math.round(cls[k] / 255 * 8), kk = Math.round(cls[k + 1] / 255 * 16);
    if (!(layer === 1 || layer === 4) || (layer === 1 && kk >= 6 && kk <= 12) || lum(alb, k) < 0.2) continue;
    const r = lum(lit, k) / lum(alb, k);
    if (sh[k] > 250) sun.push(r); else if (sh[k] < 5) shade.push(r);
  }
  const q = (a, f) => { const b = Float64Array.from(a).sort(); return b.length ? +b[Math.min(b.length - 1, Math.floor(f * b.length))].toFixed(4) : null; };
  res.low_sun = { sunlit: sun.length, shaded: shade.length, sun_p5: q(sun, 0.05), sun_p50: q(sun, 0.5), sun_p95: q(sun, 0.95),
    shade_p50: q(shade, 0.5) };
}

// ---------------------------------------------------------------- labels never overlap
{
  let overlaps = 0;
  const views = [[cx, cy, 0.12], [cx, cy, 0.3], [62600, 34400, 0.6], [61000, 33200, 1.0]];
  for (const [x, y, z] of views) {
    await go(`nosim&hour=13&date=${DATE}&x=${x}&y=${y}&z=${z}`, { vehicles: false });
    await page.waitForFunction(() => window.__v2.labelsShown && window.__v2.labelsShown.length > 0, null, { timeout: 30000 }).catch(() => {});
    await page.waitForTimeout(800);
    const boxes = await page.evaluate(() => window.__v2.labelsShown ?? []);
    for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
      const a = boxes[i].box, b = boxes[j].box;
      if (a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1) overlaps++;
    }
  }
  res.label_overlaps = overlaps;
}
res.errors = errors;
writeFileSync(join(out, "viewer.json"), JSON.stringify(res, null, 1));
await browser.close();
console.log(JSON.stringify(res.speed));
