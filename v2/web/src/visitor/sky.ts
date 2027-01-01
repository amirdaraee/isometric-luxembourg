// The day as a strip of sky (v2/docs/specs/visitor-page.md rule 3): its colours and the sun's way over it are the day's own.

const STOPS: [number, [number, number, number]][] = [[-14, [27, 32, 74]], [-7, [52, 54, 122]], [-3, [150, 92, 150]], [0, [240, 132, 106]], [4, [255, 196, 120]], [10, [150, 212, 240]], [28, [92, 184, 236]]];

/** The sky's colour for a height of the sun (degrees over the horizon). */
export function skyColour(el: number): string {
  let i = STOPS.findIndex((s) => s[0] > el);
  if (i === 0) return `rgb(${STOPS[0][1].join(" ")})`;
  if (i < 0) return `rgb(${STOPS[STOPS.length - 1][1].join(" ")})`;
  const [a, A] = STOPS[i - 1], [b, B] = STOPS[i], k = (el - a) / (b - a);
  return `rgb(${A.map((v, j) => Math.round(v + (B[j] - v) * k)).join(" ")})`;
}
/** The strip's background, midnight to midnight. */
export const skyStrip = (at: (hour: number) => number, n = 48): string => `linear-gradient(90deg, ${Array.from({ length: n + 1 }, (_, i) => `${skyColour(at(Math.min(23.99, (i / n) * 24)))} ${((i / n) * 100).toFixed(1)}%`).join(", ")})`;
/** How high the sun stands in the strip: 0 at its foot, 1 at its top; the horizon at a third. */
export const heightIn = (el: number): number => Math.max(0.08, Math.min(0.78, el >= 0 ? 0.34 + 0.44 * (el / 64) : 0.34 + 0.26 * (el / 40)));
export const clock = (hour: number): string => { const m = Math.floor(hour * 60 + 1e-6); return `${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`; };
/** In words, for those who hear the page. */
export const partOfDay = (el: number, hour: number): string => el < -6 ? "night" : el < 4 ? (hour < 12 ? "dawn" : "dusk") : hour < 12 ? "morning" : hour < 18 ? "afternoon" : "evening";
/** When the sun crosses the horizon: [rise, set] in hours. */
export function riseSet(at: (hour: number) => number): [number, number] {
  let up = 6, down = 18;
  for (let m = 1; m < 1440; m++) { const a = at((m - 1) / 60), b = at(m / 60); if (a < 0 && b >= 0) up = m / 60; if (a >= 0 && b < 0) down = m / 60; }
  return [up, down];
}
