// The three.js viewer driven by hand (v2/docs/specs/three-viewer.md, its checks): every control and every feature a
// script can tell. node scripts/three_checks.mjs [only a name's part]. V2_URL: the page (three.html).
import { chromium } from "playwright";
import { BROWSER_ARGS } from "./shot.mjs";
const base = process.env.V2_URL ?? "http://localhost:5230/three.html", only = process.argv[2] ?? "";
const browser = await chromium.launch({ headless: true, args: BROWSER_ARGS });
let bad = 0, n = 0;
const ok = (name, yes, more = "") => { n++; if (!yes) bad++; console.log(`${yes ? "ok  " : "FAIL"} ${name}${more !== "" ? "  " + more : ""}`); };
const ready = (p) => p.waitForFunction(() => { const h = window.__v2; return h && (h.error || (h.firstViewMs && h.shadowsReady && h.models && h.eventsReady && h.open !== false && h.vehicles && h.tunnelsReady !== false && h.missing() === 0)); }, null, { timeout: 40000 });
const page = async (q, opt = {}) => {
  const c = await browser.newContext({ viewport: { width: 1100, height: 750 }, hasTouch: !!opt.touch }), p = await c.newPage();
  p.errors = [];
  p.on("pageerror", (e) => p.errors.push(String(e)));
  p.on("console", (m) => { if (m.type() === "error" && !/404/.test(m.text())) p.errors.push(m.text()); });
  await p.goto(base + q + (opt.visitor ? "" : "&owner")); await ready(p);
  p.close_ = async (name) => { const e = await p.evaluate(() => [window.__v2.error, window.__v2.comp.gl.getError()]); ok(`${name}: no error`, !p.errors.length && !e[0] && !e[1], [...p.errors, ...e.filter(Boolean)].join(" | ").slice(0, 300)); await c.close(); };
  return p;
};
const V = (p) => p.evaluate(() => ({ ...window.__v2.view, h: window.__v2.heading(), t: window.__v2.tilt(), q: location.search }));
const shotSum = (p) => p.evaluate(() => { window.__v2.renderNow(); const c = document.getElementById("map"), k = document.createElement("canvas"); k.width = 110; k.height = 75;
  const x = k.getContext("2d"); x.drawImage(c, 0, 0, 110, 75); return Array.from(x.getImageData(0, 0, 110, 75).data); });
const diff = (a, b) => a.reduce((s, v, i) => s + Math.abs(v - b[i]), 0) / a.length;
const near = (a, b, e) => Math.abs(a - b) <= e;

const tests = {
  async opening() {
    // the page opens once, on a whole picture (rule 17), after 6 s one with stand-ins (main.ts PATIENCE_MS); and with nothing but stand-ins there is no hole in it
    for (const only of [false, true]) {
      const c = await browser.newContext({ viewport: { width: 1100, height: 750 } }), p = await c.newPage();
      if (only) await p.route(/\/world\/blocks\/(b|s|d|summer)_/, (r) => r.abort());
      const wide = await (await c.request.get(new URL("/world/far_shares.json", base).href)).ok();
      if (only && !wide) { await c.close(); continue; }
      await p.goto(base + "?hour=13&nosim=1&weather=clear&season=summer&z=0.5" + (wide ? "&x=60500&y=33300" : ""));
      const early = await p.evaluate(() => { const q = document.getElementById("curtain"); return !!q && !window.__v2?.open; });
      await p.waitForFunction(() => window.__v2?.open, null, { timeout: 40000 });
      const s = await p.evaluate(() => { const h = window.__v2; return { ms: Math.round(h.openMs), missing: h.lacking(), whole: h.world.whole, shadows: h.shadowsReady, names: document.querySelectorAll(".lab").length }; });
      ok(only ? "stand-ins alone make a whole picture" : "opens once, with all there", early && s.whole && s.shadows && s.names > 0 && (only ? s.missing > 0 : s.missing === 0 || s.ms > 6000), JSON.stringify(s));
      await p.waitForFunction(() => !document.getElementById("curtain"), null, { timeout: 5000 });
      await c.close();
    }
  },
  async moving() {
    const p = await page("?hour=13&nosim=1&weather=clear&season=summer");
    const a = await V(p);
    await p.mouse.move(600, 400); await p.mouse.down(); await p.mouse.move(500, 350, { steps: 4 }); await p.mouse.up();
    const b = await V(p);
    ok("drag pans", near((b.cx - a.cx) * a.scale, 100, 1) && near((b.cy - a.cy) * a.scale, 50, 1));
    await p.mouse.wheel(0, -500); await p.waitForTimeout(100);
    const c = await V(p); ok("wheel zooms", c.scale > b.scale * 1.8);
    await p.waitForTimeout(600); ok("the address follows", /x=/.test((await V(p)).q) && /z=/.test((await V(p)).q), (await V(p)).q);
    // turning about the middle: the point there stays
    const at = () => p.evaluate(() => { const h = window.__v2, d = h.depthAt(h.view.cx, h.view.cy, 0); return d; });
    await p.waitForFunction(() => window.__v2.missing() === 0);
    ok("a depth under the middle", Number.isFinite(await at()));
    await p.keyboard.press("e"); await p.waitForTimeout(1000);
    ok("E turns a quarter", (await V(p)).h === 1); await p.waitForFunction(() => window.__v2.missing() === 0);
    await p.click("#turnL"); await p.waitForTimeout(1000); ok("the button turns back", (await V(p)).h === 0);
    const d = await V(p); ok("and to the same place", near(d.cx, c.cx, 1) && near(d.cy, c.cy, 1), `${(d.cx - c.cx).toFixed(2)}, ${(d.cy - c.cy).toFixed(2)}`);
    await p.mouse.move(600, 400); await p.mouse.down({ button: "right" }); await p.mouse.move(700, 480, { steps: 5 }); await p.mouse.up({ button: "right" });
    const e = await V(p); ok("the right button turns and tilts", near(e.h, 3.6, 0.01) && near(e.t, 50, 0.5), `${e.h} ${e.t}`);
    await p.keyboard.down("Shift"); await p.mouse.down(); await p.mouse.move(650, 440, { steps: 3 }); await p.mouse.up(); await p.keyboard.up("Shift");
    const f = await V(p); ok("Shift does too", !near(f.h, e.h, 0.01) && f.t < e.t, `${f.h} ${f.t}`);
    await p.waitForTimeout(700); ok("heading and tilt in the address", /heading=3\./.test((await V(p)).q) && /tilt=/.test((await V(p)).q));
    await p.keyboard.press("r"); ok("R tilts up", (await V(p)).t > f.t); await p.keyboard.press("f");
    await p.fill("#tilt", "70"); ok("the slider tilts", (await V(p)).t === 70);
    await p.click("#compass"); await p.waitForTimeout(1000); const g = await V(p); ok("the compass goes back", g.h === 0 && g.t === 30, `${g.h} ${g.t}`);
    await p.waitForTimeout(500); ok("and the address forgets them", !/heading|tilt/.test((await V(p)).q));
    await p.close_("moving");
  },
  async returning() {                                          // (the owner, 2 Jan 2027: "when we move to another spot and come back it has to be loaded again")
    const p = await page("?nosim=1&hour=13&weather=clear&z=0.5"), asked = [];
    p.on("request", (r) => { if (/\/(blocks|plan|height|shadows)\//.test(r.url())) asked.push(r.url()); });
    const go = (d) => p.evaluate((d) => { const v = window.__v2.view; v.cx += d; window.__v2.renderNow(); }, d);
    const whole = () => p.waitForFunction(() => window.__v2.missing() === 0 && window.__v2.shadowsReady, null, { timeout: 40000 });
    await p.waitForTimeout(1500); await go(-9000); await p.waitForTimeout(300); await whole(); await p.waitForTimeout(1500);
    const there = asked.length; await go(9000); await p.waitForTimeout(1000);
    ok("a spot come back to is there at once", there > 0 && asked.length === there && await p.evaluate(() => window.__v2.lacking()) === 0, `${there} files there, ${asked.length - there} back`);
    await p.close_("returning");
  },
  async touch() {
    const p = await page("?hour=13&nosim=1&weather=clear", { touch: true }), s = await p.context().newCDPSession(p);
    const t = (type, pts) => s.send("Input.dispatchTouchEvent", { type, touchPoints: pts.map(([x, y], id) => ({ x, y, id })) });
    const a = await V(p);
    await t("touchStart", [[500, 400], [600, 400]]); for (let i = 1; i <= 5; i++) await t("touchMove", [[500 - 10 * i, 400], [600 + 10 * i, 400]]); await t("touchEnd", []);
    const b = await V(p); ok("a pinch zooms, and does not tilt", b.scale > a.scale * 1.5 && b.t === 30, `${(b.scale / a.scale).toFixed(2)}`);
    await t("touchStart", [[500, 400], [600, 400]]); for (let i = 1; i <= 8; i++) { const w = i * 0.1; await t("touchMove", [[550 - 50 * Math.cos(w), 400 - 50 * Math.sin(w)], [550 + 50 * Math.cos(w), 400 + 50 * Math.sin(w)]]); } await t("touchEnd", []);
    const c = await V(p); ok("two fingers turn", !near(c.h, 0, 0.2), c.h);
    await t("touchStart", [[500, 400], [600, 400]]); for (let i = 1; i <= 8; i++) await t("touchMove", [[500, 400 + 10 * i], [600, 400 + 10 * i]]); await t("touchEnd", []);
    const d = await V(p); ok("two fingers down tilt", d.t > 40, d.t);
    await p.close_("touch");
  },
  async panel() {
    const p = await page("?hour=13&nosim=1&weather=clear&season=summer");
    const names = await p.$$eval("#toggles input", (e) => e.length);
    let last = await shotSum(p); ok("the panel's switches", names >= 10, names);
    for (let i = 0; i < names; i++) {
      const el = p.locator("#toggles label").nth(i), name = (await el.innerText()).trim();
      const box = el.locator("input"), before = await box.isChecked();
      await box.click(); await p.waitForFunction(() => window.__v2.missing() === 0, null, { timeout: 15000 }); await p.waitForTimeout(150);
      const now = await shotSum(p), gl = await p.evaluate(() => window.__v2.comp.gl.getError());
      console.log(`     ${name}: ${before ? "off" : "on"}, picture ${diff(last, now).toFixed(3)}${gl ? " GL " + gl : ""}`);
      if (["buildings", "trees", "transport", "ground", "shadows"].some((k) => name.toLowerCase().startsWith(k))) ok(`${name} shows`, diff(last, now) > 0.05);
      await box.click(); await p.waitForFunction(() => window.__v2.missing() === 0, null, { timeout: 15000 }); await p.waitForTimeout(150);
      const back = await shotSum(p); if (diff(last, back) > 0.4) ok(`${name} comes back`, false, diff(last, back).toFixed(3));
      last = back;
    }
    const day = last;
    await p.fill("#hour", "22"); await p.waitForTimeout(400); ok("the time slider: night", diff(day, await shotSum(p)) > 20);
    await p.fill("#hour", "13");
    for (const s of ["autumn", "winter", "spring"]) { await p.selectOption("#season", s); await p.waitForFunction(() => window.__v2.missing() === 0); await p.waitForTimeout(200); const x = await shotSum(p); ok(`season ${s}`, diff(day, x) > (s === "spring" ? 0.05 : 0.3), diff(day, x).toFixed(2)); }
    await p.check("#snow"); await p.waitForTimeout(200); ok("snow", diff(day, await shotSum(p)) > 5); await p.uncheck("#snow");
    await p.selectOption("#season", "summer");
    for (const w of await p.$$eval("#weather option", (o) => o.map((x) => x.value).filter((x) => x !== "live"))) { await p.selectOption("#weather", w); await p.waitForTimeout(150); const x = await shotSum(p); console.log(`     weather ${w}: ${diff(day, x).toFixed(2)}`); }
    await p.selectOption("#weather", "clear");
    const ev = await p.$$eval("#event option", (o) => o.map((x) => x.value).filter(Boolean)); ok("events to pick", ev.length > 3, ev.join(","));
    for (const e of ev) { await p.selectOption("#event", e); await p.waitForTimeout(120); }
    ok("the sound's button", (await p.click("#sound"), await p.getAttribute("#sound", "aria-pressed")) === "true"); await p.click("#sound");
    await p.close_("panel");
  },
  async visitor() {
    // the page a visitor sees (visitor-page.md): found, moved, turned and set by the keyboard and the mouse, nothing technical in sight
    const p = await page("?hour=13&weather=clear&season=summer", { visitor: true });
    ok("none of the owner's switches", await p.isHidden("#panel") && await p.isHidden("#turn") && await p.isVisible("#vFind"));
    await p.keyboard.press("/"); await p.keyboard.type("cathedrale"); await p.waitForSelector("#vList li"); await p.keyboard.press("Enter");
    await p.waitForTimeout(3500); ok("a place found by its local name, by keyboard, with its card", await p.evaluate(() => window.__v2.infoOpen) === "notre-dame-cathedral" && await p.isVisible("#info"));
    const at = await p.evaluate(() => { const h = window.__v2, l = [...document.querySelectorAll(".lab")].find((x) => x.textContent === "Notre-Dame Cathedral")?.getBoundingClientRect(); return l ? [l.x + l.width / 2, l.y + l.height] : [h.view.cx, -1]; });
    ok("and it is in the middle of what the card leaves", near(at[0], 370, 60) && near(at[1], 375, 60), at.map(Math.round).join());
    await p.keyboard.press("Escape"); ok("Escape closes the card", await p.isHidden("#info"));
    await p.keyboard.press("/"); await p.keyboard.type("qqqq"); await p.waitForSelector("#vNone:not([hidden])"); ok("says so where nothing is found", /qqqq/.test(await p.innerText("#vNone"))); await p.click("#vClear"); await p.keyboard.press("Escape");
    // (the scale is in screen pixels, and there are fewer while the map moves: what is seen is the scale by CSS pixel)
    const css = () => p.evaluate(() => { const h = window.__v2; return h.view.scale * document.getElementById("map").clientWidth / h.comp.W; });
    const comes = async (v) => { for (let i = 0; i < 60; i++) { if (near(await css() / v, 1, 0.01)) return true; await p.waitForTimeout(100); } return false; };
    const a = await css(); await p.click("#vIn"); ok("zoom in", await comes(a * 1.6)); await p.click("#vOut"); ok("and out", await comes(a));
    await p.evaluate(() => { document.getElementById("vIn").click(); document.getElementById("vIn").click(); }); ok("two quick presses are two steps", await comes(a * 2.56));
    await p.click("#vRight"); await p.waitForTimeout(1100); ok("turn", (await V(p)).h === 1); await p.click("#vNorth"); await p.waitForTimeout(1100); ok("and back", (await V(p)).h === 0);
    await p.focus("#vHour"); await p.keyboard.press("End"); await p.waitForTimeout(300); ok("the time by keyboard: night", await p.evaluate(() => window.__v2.state.el < -6) && /23:5\d, night/.test(await p.getAttribute("#vHour", "aria-valuetext")));
    await p.click("#vNow"); await p.waitForTimeout(200); ok("and back to now", await p.isHidden("#vNow"));
    await p.click("#vSkyBtn"); await p.click('#vSeasons label:has-text("Winter")'); await p.click('#vWeathers label:has-text("Snow")'); await p.waitForTimeout(200);
    const s = await p.evaluate(() => ({ s: window.__v2.state.season, snow: window.__v2.state.snow, q: location.search })); ok("winter and snow, kept in the address", s.s === "winter" && s.snow && /season=winter/.test(s.q) && /weather=snow/.test(s.q), s.q);
    await p.keyboard.press("Escape"); ok("Escape closes the choices", await p.isHidden("#vSkyBox"));
    await p.click("#vSound"); await p.waitForTimeout(300); ok("sound on", await p.getAttribute("#vSound", "aria-pressed") === "true"); await p.click("#vSound");
    await p.click("#vSources"); ok("the sources named", /OpenStreetMap contributors/.test(await p.innerText("#vAbout")));
    await p.close_("visitor");
  },
  async sound() {
    const p = await page("?hour=12&weather=rain&season=spring&date=2026-05-06", { visitor: true }), got = [];
    p.on("request", (r) => { if (/\.mp3/.test(r.url())) got.push(r.url()); });
    await p.waitForTimeout(1000); ok("no sound is loaded before it is asked for", got.length === 0);
    await p.click("#vSound"); await p.waitForFunction(() => window.__v2.ambience.played.some((x) => x[0] === "bell"), null, { timeout: 15000 }).catch(() => {});
    const s = await p.evaluate(() => { const a = window.__v2.ambience; return { rain: a.level.rain, bells: a.played.filter((x) => x[0] === "bell").length, on: a.on }; });
    ok("then the rain and the hour's strokes", s.on && s.rain > 0.3 && s.bells === 12 && got.length > 1, JSON.stringify(s));
    const all = await p.evaluate(() => performance.getEntriesByType("resource").filter((r) => /\.mp3/.test(r.name)).length); ok("and only what is to be heard", all < 9, all);
    await p.click("#vSound"); await p.waitForTimeout(300); ok("off again", await p.evaluate(() => !window.__v2.ambience.on));
    await p.close_("sound");
  },
  async pointing() {
    const p = await page("?hour=13&nosim=1&weather=clear&season=summer");
    const named = () => p.evaluate(() => { const h = window.__v2, out = {}; for (let y = -300; y < 300; y += 12) for (let x = -500; x < 500; x += 12) { const k = h.whatAt(h.view.cx + x / h.view.scale, h.view.cy + y / h.view.scale).split(":")[0]; out[k] = (out[k] ?? 0) + 1; } return out; });
    // (from afar the fronts are drawn without their windows: those are asked for close up)
    let seen = await named(); ok("what the pointer names", ["building", "roof", "tree", "road"].every((k) => seen[k]), JSON.stringify(seen).slice(0, 160));
    const near_ = await page("?hour=13&nosim=1&weather=clear&season=summer&z=0.5"); seen = await near_.evaluate(() => { const h = window.__v2, out = {}; for (let y = -300; y < 300; y += 12) for (let x = -500; x < 500; x += 12) { const k = h.whatAt(h.view.cx + x / h.view.scale, h.view.cy + y / h.view.scale).split(":")[0]; out[k] = (out[k] ?? 0) + 1; } return out; });
    ok("what the pointer names close up", ["building", "roof", "window", "tree", "road"].every((k) => seen[k]), JSON.stringify(seen).slice(0, 160)); await near_.close_("close up");
    const at = await p.evaluate(() => { const h = window.__v2, r = document.getElementById("map").getBoundingClientRect(); for (let y = 100; y < 700; y += 9) for (let x = 320; x < 1000; x += 9) { const m = [h.view.cx + (x - r.width / 2) / h.view.scale, h.view.cy + (y - r.height / 2) / h.view.scale]; if (h.whatAt(...m) === "roof") return [x, y]; } });
    await p.mouse.move(...at); await p.waitForTimeout(100); ok("the hover's text", (await p.innerText("#tip")) === "roof");
    for (const [h, t] of [[0, 30], [1.4, 45], [2, 70]]) {
      await p.evaluate(([a, b]) => window.__v2.aim(a, b), [h, t]); await p.waitForFunction(() => window.__v2.missing() === 0); await p.waitForTimeout(300);
      const l = await p.evaluate(() => window.__v2.labelsShown.map((x) => x.name)); ok(`labels at ${h}, ${t}`, l.length > 0, l.join(", "));
    }
    await p.evaluate(() => window.__v2.aim(0, 30)); await p.waitForFunction(() => window.__v2.missing() === 0); await p.waitForTimeout(300);
    const box = await p.evaluate(() => { const l = window.__v2.labelsShown.find((x) => /Guillaume/.test(x.name)); return l?.box; });
    console.log("     label box", JSON.stringify(box));
    const slug = await p.evaluate(() => Object.keys(window.__v2.idx.info?.landmarks ?? window.__v2.idx.info ?? {}).slice(0, 3)); console.log("     info", JSON.stringify(slug));
    await p.close_("pointing");
  },
  async review() {
    const p = await page("?review&hour=13&nosim=1&weather=clear&heading=0.5&tilt=45");
    let posts = 0; await p.route("**/notes", (r) => { posts++; return r.fulfill({ status: 200, body: "[]" }); });       // (the owner's own file is left alone)
    await p.mouse.click(600, 380, { button: "right" }); await p.fill("#noteText", "a test"); await p.keyboard.press("Enter"); await p.waitForTimeout(300);
    const nn = await p.evaluate(() => window.__v2.notes()); const my = nn[nn.length - 1];
    ok("a note keeps its place, heading and tilt", my.text === "a test" && my.heading === 0.5 && my.tilt === 45 && my.at?.length === 3, JSON.stringify(my));
    const pin = () => p.evaluate(() => { const d = [...document.querySelectorAll(".note")].pop(); return [parseFloat(d.style.left), parseFloat(d.style.top)]; });
    const a = await pin(); ok("its pin is there", near(a[0], 600, 3) && near(a[1], 380, 3), a.join());
    await p.evaluate(() => window.__v2.aim(2, 30));
    await p.waitForFunction(([x, y]) => { const d = [...document.querySelectorAll(".note")].pop(); return Math.hypot(parseFloat(d.style.left) - x, parseFloat(d.style.top) - y) > 5; }, a, { timeout: 5000 }).catch(() => {}); const b = await pin(); ok("and moves with the turning", Math.hypot(a[0] - b[0], a[1] - b[1]) > 5, b.map((v) => v.toFixed()).join());
    await p.close_("review");
  },
  async living() {
    const at = await page("?hour=17.5&weather=clear&season=summer&seed=3"), far = await at.evaluate(() => { const v = window.__v2.view, W = window.__v2.idx.world.far; return { ...v, wide: !!W }; });
    if (far.wide && far.scale < 0.03) {                        // (rule 16: from so far off a car is less than a pixel)
      const a = await shotSum(at); await at.waitForTimeout(1500); ok("a whole city in view rests", diff(a, await shotSum(at)) < 0.01);
    }
    await at.close_("from afar");
    const p = await page(`?hour=17.5&weather=clear&season=summer&seed=3&x=${far.cx}&y=${far.cy}&z=0.4`);
    const draws = () => p.evaluate(() => window.__v2.world.worldStats.mapDraws), before = await draws();       // (each piece that arrives before this draws the map again)
    const a = await shotSum(p); await p.waitForTimeout(1500); const b = await shotSum(p); ok("the map moves", diff(a, b) > 0.01, diff(a, b).toFixed(3));
    const v = await p.evaluate(() => ({ frames: window.__v2.frames, draws: window.__v2.world.worldStats.mapDraws, parked: window.__v2.parked, birds: window.__v2.flocks?.length ?? window.__v2.birdsOnScreen }));
    ok("a still view's map is not drawn again", v.draws === before, JSON.stringify(v));
    await p.evaluate(() => window.__v2.aim(1.3, 55)); await p.waitForFunction(() => window.__v2.missing() === 0);
    const xray = (on) => p.waitForFunction((on) => window.__v2.xrayDrawn === on, on, { timeout: 5000 }).then(() => true, () => false);
    await p.keyboard.down("x"); ok("X held: the tunnel view", await xray(true)); await p.keyboard.up("x"); ok("let go: gone", await xray(false));
    await p.click("#xray"); await xray(true); ok("its button", await p.evaluate(() => window.__v2.xrayDrawn && window.__v2.world.stats.tunnelVehicles >= 0));
    await p.close_("living");
  },
};
const run = (list) => Promise.all(list.map(async ([k, f]) => { try { await f(); } catch (e) { ok(k, false, String(e).slice(0, 400)); } }));
const all = Object.entries(tests).filter(([k]) => k.includes(only));
await Promise.all([0, 1, 2].map(async () => { while (all.length) await run([all.shift()]); }));   // (three at a time: more pages of the joined map than a laptop's memory holds)
await browser.close();
console.log(`${n - bad} of ${n} checks`);
process.exit(bad ? 1 : 0);
