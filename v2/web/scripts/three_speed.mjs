// Frame times with the GPU's work in them, download and memory, in both viewers: node scripts/three_speed.mjs
import { chromium } from "playwright";
import { BROWSER_ARGS } from "./shot.mjs";
const base = process.env.V2_URL ?? "http://localhost:5230/";
const browser = await chromium.launch({ headless: true, args: BROWSER_ARGS });
for (const page of ["", "three.html"]) for (const z of [0, 0.4, 1.5]) {          // (0: the whole area, as first seen)
  const p = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
  let bytes = 0; const cdp = await p.context().newCDPSession(p); await cdp.send("Network.enable");
  cdp.on("Network.loadingFinished", (e) => { bytes += e.encodedDataLength; });
  const t0 = Date.now();
  await p.goto(base + page + `?hour=13&nosim=1&noui=1&weather=clear&season=summer${z ? `&z=${z}` : ""}`);
  await p.waitForFunction(() => { const h = window.__v2; return h && (h.error || (h.firstViewMs && h.shadowsReady && h.models && h.eventsReady && h.missing() === 0)); }, null, { timeout: 60000 });
  const load = Date.now() - t0;
  const r = await p.evaluate(() => {
    const h = window.__v2, gl = h.comp.gl, px = new Uint8Array(4), out = {};
    const time = (name, step) => { const t = []; for (let i = 0; i < 40; i++) { step(i); const a = performance.now(); h.renderNow(); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); t.push(performance.now() - a); } t.sort((a, b) => a - b); out[name] = [t[20], t[36]].map((v) => +v.toFixed(1)); };
    time("still", () => {}); time("pan", (i) => { h.view.cx += (i % 2 ? 7 : -7) / h.view.scale; });
    if (h.world) { time("turn", (i) => { h.aim(0.01 * i, 30); }); h.aim(0, 30); out.world = h.world.worldStats; }
    out.MB = Math.round(h.comp.stats.tilesMB); return out; });
  console.log(page || "today", z || "all", `load ${load} ms, ${(bytes / 1e6).toFixed(1)} MB;`, "ms a frame [median, 90th]:", JSON.stringify(r));
  await p.close();
}
await browser.close();
