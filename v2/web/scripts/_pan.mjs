import { chromium } from "playwright";
const b = await chromium.launch({ headless: false });
const p = await b.newPage({ viewport: { width: 1728, height: 1000 }, deviceScaleFactor: 2 });
await p.goto(process.argv[2] + "?x=60721&y=32696&z=1&noui&date=2026-12-05&hour=15");
await p.waitForFunction(() => window.__v2?.vehicles && window.__v2?.shadowsReady, null, { timeout: 60000 });
await p.waitForTimeout(2000);
const r = await p.evaluate(async (zoom) => new Promise((res) => {
  const h = window.__v2, ts = [], t0 = performance.now(); let lastDraw = h.frames;
  const draws = [];
  const f = (t) => {
    const k = (t - t0) / 1000;
    // a pan across the area and back, then a zoom out and in
    if (k < 6) h.setView(60721 + Math.sin(k * 0.9) * 2500, 32696 + Math.sin(k * 0.6) * 1200, 2);
    else if (k < 10) h.setView(61500, 33200, 2 * Math.pow(0.2, Math.sin((k - 6) / 4 * Math.PI)));
    ts.push(t); draws.push(h.lastFrameMs ?? 0);
    if (k < 10) requestAnimationFrame(f); else res({ ts, draws });
  };
  requestAnimationFrame(f);
}));
const d = r.ts.slice(1).map((t, i) => t - r.ts[i]);
const s = [...d].sort((a, b) => a - b);
const q = (x) => s[Math.floor(x * (s.length - 1))].toFixed(1);
console.log(`frames ${d.length} in 10 s; interval median ${q(0.5)} p90 ${q(0.9)} p99 ${q(0.99)} max ${q(1)} ms; over 33 ms: ${d.filter((x) => x > 33.4).length}; over 50 ms: ${d.filter((x) => x > 50).length}`);
const dr = [...r.draws].sort((a, b) => a - b);
console.log(`the map's own draw: median ${dr[Math.floor(dr.length / 2)].toFixed(1)} ms, p95 ${dr[Math.floor(dr.length * 0.95)].toFixed(1)} ms`);
console.log(JSON.stringify(await p.evaluate(() => window.__v2.comp.stats)));
await b.close();
