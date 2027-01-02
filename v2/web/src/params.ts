// Test parameters in the address (v1's testParams, kept and extended), so every view can be repeated:
//
//   ?hour=13.5             the clock fixed at that hour, Luxembourg time (default: now)
//   ?date=2026-06-21       "today" (the sun, the season, the timetable's day type)
//   ?season=winter         spring, summer, autumn or winter (default: from the date)
//   ?snow, ?snow=0         snow on up-facing surfaces (layer 11), or none; without it: as the weather has it
//   ?weather=rain          the weather (weather.ts): live (the city's now; the default on today's map), clear,
//                          cloudy, fog, drizzle, rain, snow or storm
//   ?off=trees,buildings   layers switched off (compositor.md design 5): ground, relief, water, transport,
//                          buildings, structures, trees, light, night, seasons, vehicles, look, labels;
//                          cutlight: a cutaway's opening lit as any building, not by the sky only (for the checks)
//   ?seed=42               the traffic seed
//   ?x=61000&y=33500&z=1   the view: centre in v2 map pixels (zoom 0) and the scale (screen px per map px)
//   ?v1x=&v1y=             a v1 link's centre (v1 map pixels), converted exactly (camera.md)
//   ?debug=albedo|layer|shadow|depth|normal|vehicles   what the final pass shows (checks and screenshots)
//   ?simtime=3600          seconds to run the traffic before the first frame (busy streets at once)
//   ?nosim                 no vehicles moving (still frames)
//   ?xray                  tunnel view on (tunnel-view.md): the city faded, the tunnels and what moves in them shown;
//                          ?off=casemates leaves the Bock casemates out; ?debug=xid|xdepth for its checks
//   ?cutaway               the landmark cutaways on (landmark-cutaways.md): each landmark cut open in place;
//                          ?cutaway=cathedral,palace only those
//   ?review                review notes (notes.ts): right-click or Alt-click a place to write a note on it
//   ?event=winterlights    that event's objects, whatever the date (layer 13; default: the events of the date);
//                          ?off=events for none
//   ?heading=1             the camera turned (heading.ts): 1 to 3 quarter turns counter-clockwise from the south-east
//                          (the map turned clockwise on the screen); the ↺ ↻ buttons and Q and E turn it
//                          In the three.js viewer (three.html) any number of quarter turns: ?heading=0.5
//   ?owner                 three.html with every switch (the panel); without it the visitor's page (visitor-page.md)
//   ?tilt=60               the three.js viewer only: the camera's height above the horizon, 15 to 89 degrees (30)
//
// The address follows the view: once the view rests, x, y and z (and hour, when it was set, and the heading, when it
// is not 0) are written back to it. x and y are the heading's own map pixels.

export type Season = "spring" | "summer" | "autumn" | "winter";
export const LAYERS = ["ground", "relief", "water", "transport", "buildings", "structures", "trees"] as const;
export type LayerName = (typeof LAYERS)[number];

const WORLD = typeof document !== "undefined" && document.documentElement.dataset.base !== undefined;     // three.html
const q = new URLSearchParams(typeof location === "undefined" ? "" : location.search);

function num(name: string): number | null {
  const v = q.get(name);
  if (v === null || v.trim() === "") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

const SEASONS: Season[] = ["spring", "summer", "autumn", "winter"];
const hour = num("hour");
const season = q.get("season") as Season | null;
const dm = q.get("date")?.match(/^(\d{4})-(\d{2})-(\d{2})$/);

export const params = {
  hour: hour !== null && hour >= 0 && hour < 24 ? hour : null,
  date: dm ? { y: +dm[1], m: +dm[2], d: +dm[3] } : null,
  season: season && SEASONS.includes(season) ? season : null,
  snow: q.has("snow") ? q.get("snow") !== "0" : null as boolean | null,     // null: as the weather has it
  weather: q.has("weather") ? q.get("weather") : null,
  off: new Set((q.get("off") ?? "").split(",").map((s) => s.trim()).filter(Boolean)),
  seed: num("seed"),
  planes: q.has("planes"),
  x: num("x"), y: num("y"), z: num("z"),
  v1x: num("v1x"), v1y: num("v1y"),
  debug: q.get("debug") ?? "",
  simtime: num("simtime") ?? 600,
  nosim: q.has("nosim"),
  xray: q.has("xray"),
  cutaway: q.get("cutaway"),          // null: off; "": every landmark; "a,b": those
  ui: !q.has("noui"),
  review: q.has("review"),
  owner: !WORLD || q.has("owner") || q.has("review"),          // false: the visitor's page (visitor/page.ts)
  event: q.get("event") || null,
  heading: WORLD ? (((num("heading") ?? 0) % 4) + 4) % 4 : [1, 2, 3].includes(num("heading") ?? 0) ? (num("heading") as number) : 0,
  tilt: WORLD ? Math.max(15, Math.min(89, num("tilt") ?? 30)) : 30,
};

/** "Now", unless ?date= is given: then that day at ?hour= (else noon), Luxembourg time. */
export function today(): Date {
  const d = params.date;
  if (!d) return new Date();
  const h = params.hour ?? 12;
  return luxDate(d.y, d.m, d.d, h);
}

const HOUR = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Luxembourg", hour: "2-digit", hourCycle: "h23" });     // (made once: a day's sunrise asks hundreds of times)
/** The instant of a Luxembourg wall-clock time (Europe/Luxembourg, with summer time). */
export function luxDate(y: number, m: number, d: number, hour: number): Date {
  const guess = Date.UTC(y, m - 1, d) + Math.round(hour * 3600_000);   // to the millisecond
  for (const off of [1, 2]) {
    const t = new Date(guess - off * 3600_000);
    const parts = HOUR.formatToParts(t).find((p) => p.type === "hour");
    if (parts && +parts.value === Math.floor(hour)) return t;
  }
  return new Date(guess - 3600_000);
}

/** Do the cafés' terraces stand on this day? From April to the end of October. */
export function terraceSeason(t: Date): boolean {
  const m = +new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Luxembourg", month: "numeric" }).format(t);
  return m >= 4 && m <= 10;
}

/** Are the broadleaved trees leafless on this day? From 15 November to the end of March (the owner, 1 Dec 2026:
 * "trees in winter and end of automn does not have leaves"; here the leaves are down by mid November and the buds
 * open in April). */
export function bareOf(date: Date): boolean {
  const m = date.getUTCMonth() + 1, d = date.getUTCDate();
  return m === 12 || m <= 3 || (m === 11 && d >= 15);
}

export function seasonOf(date: Date): Season {
  const m = date.getUTCMonth() + 1;
  return m >= 3 && m <= 5 ? "spring" : m >= 6 && m <= 8 ? "summer" : m >= 9 && m <= 11 ? "autumn" : "winter";
}
