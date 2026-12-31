// What the three.js viewer has reached after a few seconds, with its errors:
// node scripts/three_probe.mjs "<query>" out.png [seconds] ["js to evaluate"]
import { open } from "./shot.mjs";
const [q, out, secs, js] = process.argv.slice(2);
const { browser, page, errors, base } = await open(process.env.V2_URL ?? "http://localhost:5230/three.html", 1600, 1000);
page.on("response", (r) => { if (r.status() >= 400) errors.push(`${r.status()} ${r.url()}`); });
page.on("console", (m) => { if (m.type() === "warning") errors.push(m.text().slice(0, 600)); });
try {
  await page.goto(base + q, { timeout: 20000 });
  const end = Date.now() + 1000 * +(secs ?? 15);
  let s;
  do {
    await page.waitForTimeout(300);
    s = await page.evaluate(() => { const h = window.__v2 ?? {}; let m = null; try { m = h.missing?.(); } catch (e) { m = String(e); }
      return { error: h.error, first: h.firstViewMs, shadows: h.shadowsReady, vehicles: !!h.vehicles, models: !!h.models, events: h.eventsReady, missing: m,
        pending: h.world?.pending, owed: h.world && !h.world.seenNow, stats: h.world?.stats, world: h.world?.worldStats, gl: h.world?.gl.getError() }; });
  } while (Date.now() < end && !(s.missing === 0 && s.first && s.shadows && s.models && s.events) && !s.error);
  await page.waitForTimeout(300);
  console.log(JSON.stringify(s));
  if (js) console.log(JSON.stringify(await page.evaluate(js)));
  await page.locator("#map").screenshot({ path: out, timeout: 8000 });
} finally {
  console.log([...new Set(errors)].slice(0, 12).join("\n"));
  await browser.close();
}
