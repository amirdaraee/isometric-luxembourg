// The three.js viewer against today's, from the first camera (three-viewer.md T3): what is at the same map points, and
// how far. node scripts/three_agree.mjs [views across]. V2_URL: the server's root.
import { chromium } from "playwright";
import { BROWSER_ARGS } from "./shot.mjs";
const base = process.env.V2_URL ?? "http://localhost:5230/", N = +(process.argv[2] ?? 3);
const browser = await chromium.launch({ headless: true, args: BROWSER_ARGS });
const read = async (page) => {
  const p = await browser.newPage({ viewport: { width: 1200, height: 800 } }), out = [];
  await p.goto(base + page + "?hour=13&nosim=1&noui=1&weather=clear&season=summer&off=works");
  const ready = () => p.waitForFunction(() => { const h = window.__v2; return h && (h.error || (h.firstViewMs && h.missing() === 0)); }, null, { timeout: 60000 });
  await ready();
  const e = await p.evaluate(() => window.__v2.idx.extent_px);
  for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) {
    await p.evaluate(([x, y]) => window.__v2.setView(x, y, 1), [e[0] + (e[2] - e[0]) * (i + 0.5) / N, e[1] + (e[3] - e[1]) * (j + 0.5) / N]);
    await p.waitForTimeout(250); await ready(); await p.waitForTimeout(150);
    const ask = () => p.evaluate(() => { const h = window.__v2, r = []; for (let y = -390; y < 390; y += 7) for (let x = -590; x < 590; x += 7) {
      const b = h.bufferAt(h.view.cx + x, h.view.cy + y, h.comp.level(h.view)); r.push(b && b.id && Number.isFinite(b.depth) ? [b.id & 255, Math.round(b.depth * 100) / 100] : [0, null]); } return r; });
    await ask(); await p.waitForTimeout(700);                       // (today's viewer loads its buffers when first asked)
    out.push(...await ask());
  }
  await p.close();
  return out;
};
const [a, b] = await Promise.all([read(""), read("three.html")]);
await browser.close();
const kind = (c) => c === 0 ? "nothing" : c === 1 ? "ground" : c === 3 ? "water" : c < 10 && c > 3 ? "way" : [18, 19].includes(c) ? "tree" : [11, 12, 13, 14, 22, 23, 24, 25].includes(c) ? "building" : "structure";
let same = 0, near = 0, on = 0; const pairs = {}, far = {};
a.forEach(([c, d], i) => {
  const [k, e] = b[i], x = kind(c), y = kind(k);
  if (d === null && e === null) return;
  on++;
  if (x === y) same++; else pairs[`${x} -> ${y}`] = (pairs[`${x} -> ${y}`] ?? 0) + 1;
  if (d !== null && e !== null && Math.abs(d - e) < 0.5) near++; else if (x === y) far[x] = (far[x] ?? 0) + 1;
});
const top = (o) => Object.entries(o).sort((p, q) => q[1] - p[1]).slice(0, 8).map(([k, v]) => `${k} ${(100 * v / on).toFixed(2)}%`).join(", ");
console.log(`${on} points on the map; the same kind of thing ${(100 * same / on).toFixed(2)}%, its depth within 0.5 m ${(100 * near / on).toFixed(2)}%`);
console.log("another thing:", top(pairs)); console.log("the same thing, another depth:", top(far));
