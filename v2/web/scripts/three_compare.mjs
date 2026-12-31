// Pictures of many views in one go, in one browser: node scripts/three_compare.mjs jobs.json <folder>
// jobs: [{ name, q, page: "" (today's viewer) | "three.html", w, h, js }]. Says what failed; js is run before the picture.
import { readFileSync, mkdirSync } from "node:fs";
import { chromium } from "playwright";
import { BROWSER_ARGS } from "./shot.mjs";
const [file, out] = process.argv.slice(2), jobs = JSON.parse(readFileSync(file, "utf8")), base = process.env.V2_URL ?? "http://localhost:5230/";
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ headless: true, args: BROWSER_ARGS });
const t0 = Date.now();
const run = async (j) => {
  const page = await browser.newPage({ viewport: { width: j.w ?? 1000, height: j.h ?? 700 }, deviceScaleFactor: j.dpr ?? 1 }), errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !/404|READ-usage/.test(m.text())) errors.push(m.text().slice(0, 300)); });
  try {
    await page.goto(base + (j.page ?? "three.html") + j.q, { timeout: 20000 });
    await page.waitForFunction(() => { const h = window.__v2; return h && (h.error || (h.firstViewMs && h.shadowsReady && (!h.idx.models || h.models) && h.eventsReady && h.missing() === 0
      && (!location.search.includes("xray") || h.tunnelsReady))); }, null, { timeout: 30000 });
    await page.waitForTimeout(300);
    if (j.js) { const r = await page.evaluate(j.js); if (r !== undefined && r !== null) console.log(j.name, JSON.stringify(r)); await page.waitForTimeout(j.wait ?? 500); }
    await page.screenshot({ path: `${out}/${j.name}.png`, timeout: 20000 });
  } catch (e) { errors.push(String(e).slice(0, 200)); }
  if (errors.length) console.log(j.name, [...new Set(errors)].slice(0, 4).join(" | "));
  await page.close();
};
for (let i = 0; i < jobs.length; i += 3) await Promise.all(jobs.slice(i, i + 3).map(run));
await browser.close();
console.log(jobs.length, "views", ((Date.now() - t0) / 1000).toFixed(1), "s");
