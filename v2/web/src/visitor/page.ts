// The visitor's page (v2/docs/specs/visitor-page.md): find a place, zoom, turn, sound, the time of day, the weather and the season. All else is on the owner's (?owner).
import type { Season } from "../params.ts";
import type { WeatherKind } from "../weather.ts";
import SOUNDS from "../sounds/list.json";
import { search, type Found } from "./search.ts";
import { clock, heightIn, partOfDay, riseSet, skyStrip } from "./sky.ts";

export interface Map3 {
  names(): Promise<Found[]>;
  go(f: Found): void;                                 // ... and mark it
  forget(): void;                                     // the mark taken away
  zoom(k: number): void;
  turn(dir: 1 | -1): void;
  north(): void;
  needle(): number;                                   // degrees
  hour(): { hour: number; el: number; now: boolean };
  setHour(h: number | null): void;
  sunAt(h: number): number;                           // its height at an hour of the day shown
  season(): { picked: Season | null; is: Season };
  setSeason(s: Season | null): void;
  weather(): { picked: WeatherKind | "live"; is: string | null; temp?: number };
  setWeather(w: WeatherKind | "live"): void;
  sound(): boolean;
  setSound(on: boolean): Promise<void>;
  changed: () => void;                                // called when any of these has changed
}

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const SEASON: Record<Season, string> = { spring: "Spring", summer: "Summer", autumn: "Autumn", winter: "Winter" };
const SKY: Record<WeatherKind, string> = { clear: "Clear", cloudy: "Cloudy", fog: "Fog", drizzle: "Drizzle", rain: "Rain", snow: "Snow", storm: "Storm" };
const OFFERED: WeatherKind[] = ["clear", "cloudy", "fog", "rain", "snow", "storm"];

export function open(map: Map3) {
  // ------------------------------------------------------------------ find
  const ask = $<HTMLInputElement>("vAsk"), list = $<HTMLUListElement>("vList"), none = $("vNone"), clear = $<HTMLButtonElement>("vClear");
  let all: Found[] | null = null, got: Found[] = [], on = 0;
  const shut = () => { got = []; list.replaceChildren(); list.hidden = none.hidden = true; ask.setAttribute("aria-expanded", "false"); ask.removeAttribute("aria-activedescendant"); };
  const mark = (i: number) => {
    on = i;
    [...list.children].forEach((li, j) => li.setAttribute("aria-selected", String(j === i)));
    if (got.length) { ask.setAttribute("aria-activedescendant", `vf${i}`); list.children[i]?.scrollIntoView({ block: "nearest" }); }
  };
  const take = (f: Found) => { ask.value = f.name; clear.hidden = false; shut(); ask.blur(); map.go(f); };
  const look = async () => {
    const q = ask.value;
    clear.hidden = !q;
    if (!q.trim()) return shut();
    all ??= await map.names();
    if (ask.value !== q) return;
    got = search(all, q);
    none.hidden = got.length > 0;
    none.textContent = got.length ? "" : `No street or place here is called “${q.trim()}”. Try part of its name.`;
    list.hidden = !got.length;
    ask.setAttribute("aria-expanded", String(got.length > 0));
    list.replaceChildren(...got.map((f, i) => {
      const li = document.createElement("li"), small = document.createElement("small");
      li.id = `vf${i}`; li.setAttribute("role", "option"); li.textContent = f.name; small.textContent = f.what; li.append(small);
      li.addEventListener("pointerdown", (e) => e.preventDefault());
      li.addEventListener("click", () => take(f));
      return li;
    }));
    mark(0);
  };
  ask.addEventListener("input", () => { void look(); });
  ask.addEventListener("focus", () => { void map.names().then((n) => { all = n; }); ask.select(); });
  ask.addEventListener("blur", shut);
  ask.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); if (got.length) mark((on + (e.key === "ArrowDown" ? 1 : got.length - 1)) % got.length); else void look(); }
    else if (e.key === "Enter") { e.preventDefault(); if (got[on]) take(got[on]); else void look().then(() => { if (got[0]) take(got[0]); }); }
    else if (e.key === "Escape") { e.stopPropagation(); if (got.length || !none.hidden) shut(); else ask.blur(); }
  });
  clear.addEventListener("click", () => { ask.value = ""; clear.hidden = true; shut(); map.forget(); ask.focus(); });
  // ------------------------------------------------------------------ move
  $("vIn").addEventListener("click", () => map.zoom(1.6)); $("vOut").addEventListener("click", () => map.zoom(1 / 1.6));
  $("vLeft").addEventListener("click", () => map.turn(-1)); $("vRight").addEventListener("click", () => map.turn(1)); $("vNorth").addEventListener("click", () => map.north());
  window.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.target instanceof HTMLInputElement) return;
    if (e.key === "/") { e.preventDefault(); ask.focus(); } else if (e.key === "+" || e.key === "=") map.zoom(1.6); else if (e.key === "-") map.zoom(1 / 1.6);
  });
  // ------------------------------------------------------------------ sound
  const sound = $<HTMLButtonElement>("vSound");
  const showSound = () => { const s = map.sound(); sound.setAttribute("aria-pressed", String(s)); sound.title = s ? "Turn sound off" : "Turn sound on"; $("vWaves").toggleAttribute("hidden", !s); $("vMute").toggleAttribute("hidden", s); };
  sound.addEventListener("click", () => { void map.setSound(!map.sound()).then(showSound); });
  // ------------------------------------------------------------------ the day
  const day = $("vDay"), hour = $<HTMLInputElement>("vHour"), disc = $("vDisc"), time = $("vTime"), now = $("vNow");
  let strip = "";
  const showDay = () => {
    const h = map.hour(), key = [4, 8, 12, 16, 20].map((x) => map.sunAt(x).toFixed(1)).join();
    if (key !== strip) {
      strip = key;
      day.style.background = skyStrip(map.sunAt);
      $("vWay").setAttribute("d", Array.from({ length: 97 }, (_, i) => `${i ? "L" : "M"}${(i / 96 * 1000).toFixed(1)} ${(100 - 100 * heightIn(map.sunAt(Math.min(23.99, i / 4)))).toFixed(1)}`).join(""));
      const [up, down] = riseSet(map.sunAt); day.title = `Sunrise ${clock(up)}, sunset ${clock(down)}`;
    }
    const x = h.hour / 24 * 100;
    disc.style.left = `clamp(15px, ${x}%, calc(100% - 15px))`; disc.style.top = `${100 - 100 * heightIn(h.el < -3 ? -h.el : h.el)}%`; disc.classList.toggle("moon", h.el < -3);      // (by night the moon, as high as the sun is deep)
    time.textContent = clock(h.hour);
    time.style.left = `clamp(4px, ${x}% ${x > 55 ? "- 78px" : "+ 20px"}, calc(100% - 62px))`;
    if (document.activeElement !== hour || h.now) hour.value = String(h.hour);
    hour.setAttribute("aria-valuetext", `${clock(h.hour)}, ${partOfDay(h.el, h.hour)}`);
    now.hidden = h.now; now.classList.toggle("left", x > 55);
    document.documentElement.classList.toggle("night", h.el < -4);
  };
  hour.addEventListener("input", () => map.setHour(Math.min(23.983, +hour.value)));
  now.addEventListener("click", () => { map.setHour(null); hour.focus(); });
  // ------------------------------------------------------------------ weather and season
  const btn = $<HTMLButtonElement>("vSkyBtn"), box = $("vSkyBox"), src = $<HTMLButtonElement>("vSources"), about = $("vAbout");
  const radios = (into: string, name: string, rows: [string, string][], pick: (v: string) => void) => $(into).replaceChildren(...rows.map(([v, text]) => {
    const l = document.createElement("label"), i = document.createElement("input");
    i.type = "radio"; i.name = name; i.value = v; i.addEventListener("change", () => pick(v)); l.append(i, text);
    return l;
  }));
  radios("vWeathers", "vw", [["live", "As it is now"], ...OFFERED.map((k): [string, string] => [k, SKY[k]])], (v) => map.setWeather(v as WeatherKind | "live"));
  radios("vSeasons", "vs", [["auto", "As it is now"], ...Object.entries(SEASON)], (v) => map.setSeason(v === "auto" ? null : v as Season));
  const showSky = () => {
    const w = map.weather(), s = map.season();
    const what = w.picked !== "live" ? SKY[w.picked] : w.is ? SKY[w.is as WeatherKind] : "Clear";
    btn.querySelector("b")!.textContent = `${what}${w.picked === "live" && w.temp !== undefined ? `, ${Math.round(w.temp)} °C` : ""}`;
    btn.querySelector("small")!.textContent = SEASON[s.is];
    btn.setAttribute("aria-label", `Weather and season: ${what}, ${SEASON[s.is]}`);
    $("vSkyIcon").setAttribute("href", `#i-${{ clear: "sun", cloudy: "cloud", fog: "fog", drizzle: "rain", rain: "rain", snow: "snow", storm: "storm" }[w.picked !== "live" ? w.picked : (w.is as WeatherKind | null) ?? "clear"]}`);
    for (const [n, v] of [["vw", w.picked], ["vs", s.picked ?? "auto"]]) { const i = box.querySelector<HTMLInputElement>(`input[name=${n}][value=${v}]`); if (i) i.checked = true; }
  };
  const fold = (b: HTMLElement, p: HTMLElement) => {
    const set = (open: boolean) => { p.hidden = !open; b.setAttribute("aria-expanded", String(open)); };
    b.addEventListener("click", () => set(p.hidden));
    document.addEventListener("pointerdown", (e) => { if (!p.hidden && !p.contains(e.target as Node) && !b.contains(e.target as Node)) set(false); });
    window.addEventListener("keydown", (e) => { if (e.key === "Escape" && !p.hidden) { set(false); b.focus(); } });
  };
  fold(btn, box); fold(src, about);
  // who made the recordings (each maker asks to be named with the licence)
  const told = new Set<string>();
  $("vSounds").replaceChildren(...SOUNDS.credits.filter((c) => !told.has(c.page) && told.add(c.page)).map((c) => {
    const li = document.createElement("li"), a = document.createElement("a");
    a.href = c.page; a.target = "_blank"; a.rel = "noopener"; a.textContent = c.title.replace(/\.\w+$/, ""); li.append(a, `, ${c.by} (${c.licence})`);
    return li;
  }));
  let asked = false;
  const show = () => { asked = false; showDay(); showSky(); $("vNeedle").style.transform = `rotate(${map.needle()}deg)`; };
  map.changed = () => { if (!asked) { asked = true; requestAnimationFrame(show); } };
  show(); showSound();
  $("visitor").hidden = false;
}
