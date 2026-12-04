// Layer 15: labels and pins, never in the tiles (OTHERS P8), decluttered by importance and zoom, hidden when their
// ground point is behind a nearer surface (layer 8's depth).
//
// The owner, 4 Dec 2026: "labels when enabled, make the map so crowded" (asked, they chose "by importance and zoom",
// as Google's maps do). A label has a tier: 1 the city's best-known places and its quarters, seen from afar; 2 the
// other landmarks; 3 the streets; 4 the small places (a plaque, an office, an artwork), seen only from near. A name
// that reads as a code ("LB004") or a word of one or two letters is never shown, nor a name a nearer tier already
// shows within SAME_M map pixels, and every label keeps GAP_PX clear round it.

export interface Label {
  name: string; cat: string; src: string; px: number; py: number; depth: number; prio: number; angle?: number;
  slug?: string; v1_px?: [number, number];
}
export interface Box { x0: number; y0: number; x1: number; y1: number }

/** The landmarks a visitor knows the city by: shown at every zoom, with the quarters. */
export const FAMOUS = new Set([
  "grand-ducal-palace", "notre-dame-cathedral", "bock-casemates", "gelle-fra", "chemin-de-la-corniche",
  "neumunster-abbey", "grand-duchess-charlotte-bridge", "mudam", "place-guillaume-ii", "place-d-armes",
  "pfaffenthal-panoramic-lift", "pulvermuhl-viaduct", "fort-thungen-three-acorns-museum", "wenceslas-wall",
  "three-towers-gate", "place-de-la-constitution", "national-museum-of-history-and-art", "petrusse-casemates",
]);

export const GAP_PX = 8;          // clear space round every label
export const SAME_PX = 80;        // map px: a name within this of one already shown is the same place, named again

/** A label's tier (1 shown from afar ... 4 only from near), or 0: never shown. */
export function tier(l: Label): number {
  const n = l.name.trim();
  if (n.length <= 2 || /^[A-Z]{1,3}\d{2,}$/.test(n)) return 0;
  if (l.src === "quarter") return 1;
  if (l.prio <= 1) return l.slug && FAMOUS.has(l.slug) ? 1 : 2;
  if (l.cat === "street") return 3;
  return 4;
}

/** The highest tier shown at a scale (CSS px per map px). The whole commune fits a laptop's window at about 0.08. */
export function maxTier(scale: number): number {
  return scale < 0.16 ? 1 : scale < 0.4 ? 2 : scale < 0.9 ? 3 : 4;
}

export function overlaps(a: Box, b: Box): boolean {
  return a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;
}

/**
 * Which labels to show: by tier, then priority, each placed if its box (with GAP_PX round it) overlaps none placed
 * before (collision culling, layer-15 rule 2), it names no place already shown near by, and its point is not hidden
 * (`hidden(label)`). `scale` is CSS px per map px; `toScreen` gives the anchor in CSS px and `measure` the text width.
 */
export function declutter(labels: Label[], scale: number, toScreen: (l: Label) => [number, number],
  measure: (l: Label) => number, hidden: (l: Label) => boolean, view: { w: number; h: number }): { l: Label; box: Box; x: number; y: number }[] {
  const out: { l: Label; box: Box; x: number; y: number }[] = [];
  const mt = maxTier(scale);
  const ranked = labels.map((l) => ({ l, t: tier(l) })).filter((r) => r.t > 0 && r.t <= mt)
    .sort((a, b) => a.t - b.t || a.l.prio - b.l.prio || (a.l.src === "landmark" ? -1 : 0) - (b.l.src === "landmark" ? -1 : 0)
      || a.l.name.localeCompare(b.l.name));
  for (const { l } of ranked) {
    const [x, y] = toScreen(l);
    if (x < -50 || y < -20 || x > view.w + 50 || y > view.h + 20) continue;
    if (out.some((o) => Math.hypot(o.l.px - l.px, o.l.py - l.py) < SAME_PX && o.l.cat !== "street" && l.cat !== "street")) continue;
    const w = measure(l), h = l.prio <= 2 ? 22 : 16;
    const box = { x0: x - w / 2 - 3, y0: y - h - 6, x1: x + w / 2 + 3, y1: y + 2 };
    const padded = { x0: box.x0 - GAP_PX, y0: box.y0 - GAP_PX, x1: box.x1 + GAP_PX, y1: box.y1 + GAP_PX };
    if (out.some((o) => overlaps(o.box, padded))) continue;
    if (hidden(l)) continue;
    out.push({ l, box, x, y });
  }
  return out;
}
