// How heavy the three.js page is (v2/docs/specs/three-viewer.md rule 17): node scripts/three_speed.mjs [folder for the pictures of loading]
// Per device: what is downloaded and when things are there, a drag's and a still view's pictures a second, memory held.
import { chromium } from "playwright";
import { mkdirSync } from "node:fs";
import { BROWSER_ARGS } from "./shot.mjs";
const base = process.env.V2_URL ?? "http://localhost:5232/three.html", dir = process.argv[2], only = process.env.ONLY ?? "";
if (dir) mkdirSync(dir, { recursive: true });
// cpu: how many times slower than this machine; net: megabits a second. The graphics card cannot be slowed: its share is told apart.
const DEVICES = { "laptop, dense screen": { w: 1440, h: 900, dpr: 2, cpu: 1, net: 0 }, "office laptop": { w: 1440, h: 800, dpr: 1.25, cpu: 4, net: 50 },
  phone: { w: 390, h: 844, dpr: 3, cpu: 4, net: 20, touch: true } };
const b = await chromium.launch({ headless: true, args: BROWSER_ARGS });
for (const [name, d] of Object.entries(DEVICES)) {
  if (!name.includes(only)) continue;
  const c = await b.newContext({ viewport: { width: d.w, height: d.h }, deviceScaleFactor: d.dpr, hasTouch: !!d.touch, isMobile: !!d.touch }), p = await c.newPage();
  const cdp = await c.newCDPSession(p); await cdp.send("Network.enable");
  if (d.cpu > 1) await cdp.send("Emulation.setCPUThrottlingRate", { rate: d.cpu });
  if (d.net) await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 40, downloadThroughput: d.net * 125000, uploadThroughput: 1e6 });
  let bytes = 0, files = 0, atFirst = null; cdp.on("Network.loadingFinished", (e) => { bytes += e.encodedDataLength; files++; });
  await p.addInitScript(() => { window.__f = []; let l = 0; const g = (t) => { if (l) window.__f.push(t - l); l = t; requestAnimationFrame(g); }; requestAnimationFrame(g); });
  const t0 = Date.now(), at = () => ((Date.now() - t0) / 1000).toFixed(1);
  await p.goto(base + "?heading=0&tilt=30&x=60500&y=33300&z=" + (d.touch ? 0.35 * d.dpr / 2 : 0.5) + "&hour=13&date=2026-06-21");
  const shots = dir ? (async () => { for (let i = 0; i < 14; i++) { try { await p.screenshot({ path: `${dir}/${name.split(",")[0].replace(" ", "-")}-${i}-${at()}s.png`, timeout: 15000 }); } catch { /* busy */ } await p.waitForTimeout(250); } })() : null;
  await p.waitForFunction(() => window.__v2?.open, null, { timeout: 120000 }); atFirst = [at(), (bytes / 1e6).toFixed(1), files];
  await p.waitForFunction(() => window.__v2.vehicles && window.__v2.shadowsReady, null, { timeout: 180000 }); const all = [at(), (bytes / 1e6).toFixed(1), files];
  await shots; await p.waitForFunction(() => window.__v2.missing() === 0); await p.waitForTimeout(1500);
  const rate = async (ms, f) => { await p.evaluate(() => { window.__f.length = 0; window.__n = window.__v2.frames; }); const t = Date.now(); await f(ms); const s = (Date.now() - t) / 1000;
    return p.evaluate((s) => { const a = [...window.__f].sort((x, y) => x - y); return { drawn_a_second: Math.round((window.__v2.frames - window.__n) / s), worst_5pct_ms: Math.round(a[Math.floor(a.length * 0.95)]) }; }, s); };
  const still = await rate(3000, (ms) => p.waitForTimeout(ms));
  const drag = await rate(3000, async (ms) => { const X = d.w / 2, Y = d.h / 2, e = Date.now() + ms; await p.mouse.move(X, Y); await p.mouse.down(); let i = 0; while (Date.now() < e) { i++; await p.mouse.move(X + 120 * Math.sin(i / 25), Y + 80 * Math.cos(i / 25)); await p.waitForTimeout(8); } await p.mouse.up(); });
  const more = await p.evaluate(() => { const h = window.__v2, gl = h.comp.gl, px = new Uint8Array(4); h.renderNow(); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); const t = performance.now(); for (let i = 0; i < 8; i++) { h.renderNow(); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); }
    return { sharpness: +(h.comp.W / innerWidth).toFixed(2), one_picture_ms: Math.round((performance.now() - t) / 8), pixels_M: +(h.comp.W * h.comp.H / 1e6).toFixed(1), heap_MB: Math.round(performance.memory.usedJSHeapSize / 1e6), triangles_M: +(h.world.worldStats.triangles / 1e6).toFixed(1), textures_MB: Math.round(h.world.worldStats.groundMB + h.world.worldStats.blocksMB) }; });
  console.log(name, "\n  opens: s, MB, files", ...atFirst, "| everything", ...all, "\n  still", JSON.stringify(still), "drag", JSON.stringify(drag), "\n ", JSON.stringify(more));
  await c.close();
}
await b.close();
