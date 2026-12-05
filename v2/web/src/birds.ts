// Birds over the city (the owner, 4 Dec 2026: "I want birds going around (don't over do it)"). A few small flocks,
// each circling slowly over a place the map names (a quarter or a landmark over a valley), 35 to 80 m up, in a loose
// group that breathes in and out; each bird flaps, then glides. By day only: they go to roost at dusk. They are drawn
// on a canvas over the map (main.ts), never in the tiles; a bird is a small dark "v" seen from above and the side.

export interface Flock {
  c: [number, number, number];    // the middle it circles over (local E, N from the origin, z), m
  r: number;                      // the circle's radius, m
  w: number;                      // radians a second round it (negative: clockwise)
  a0: number;                     // where on the circle it starts
  birds: { o: [number, number, number]; ph: number; glide: number }[];   // each bird's place in the group, its wing beat's phase, how long it glides
}

/** A small deterministic random (so a page shows the same flocks each time it opens). */
function rnd(seed: number): () => number {
  let s = seed >>> 0;
  return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; };
}

export const FLOCKS = 4;            // how many flocks: few
export const PER_FLOCK = [5, 11];   // birds in a flock, at least and at most

/** The flocks over `places` (local E, N and ground z of each): FLOCKS of them, over places chosen by `seed`. */
export function makeFlocks(places: [number, number, number][], seed = 7): Flock[] {
  const R = rnd(seed), out: Flock[] = [];
  if (!places.length) return out;
  // spread over the map: the first place by the seed, then each the farthest from those chosen
  const chosen: [number, number, number][] = [places[Math.floor(R() * places.length)]];
  while (chosen.length < Math.min(FLOCKS, places.length)) {
    let best = places[0], bd = -1;
    for (const q of places) {
      const d = Math.min(...chosen.map((c) => Math.hypot(c[0] - q[0], c[1] - q[1])));
      if (d > bd) { bd = d; best = q; }
    }
    chosen.push(best);
  }
  for (let i = 0; i < chosen.length; i++) {
    const p = chosen[i];
    const n = PER_FLOCK[0] + Math.floor(R() * (PER_FLOCK[1] - PER_FLOCK[0] + 1));
    const birds = Array.from({ length: n }, () => ({
      o: [(R() - 0.5) * 22, (R() - 0.5) * 22, (R() - 0.5) * 6] as [number, number, number],
      ph: R() * Math.PI * 2, glide: 0.3 + R() * 0.4,
    }));
    out.push({ c: [p[0] + (R() - 0.5) * 120, p[1] + (R() - 0.5) * 120, p[2] + 35 + R() * 45], r: 60 + R() * 90,
      w: (R() < 0.5 ? -1 : 1) * (0.05 + R() * 0.05), a0: R() * Math.PI * 2, birds });
  }
  return out;
}

/** Where each bird of a flock is at t seconds (local E, N, z), the way it flies (radians from east, counter-clockwise),
 * and how far its wings are up (-1 down to 1 up; 0 gliding, wings out). */
export function birdsAt(f: Flock, t: number): { p: [number, number, number]; heading: number; wing: number }[] {
  const a = f.a0 + f.w * t;
  const breathe = 1 + 0.25 * Math.sin(t * 0.21 + f.a0);
  const cx = f.c[0] + f.r * Math.cos(a), cy = f.c[1] + f.r * Math.sin(a);
  const heading = a + (f.w > 0 ? Math.PI / 2 : -Math.PI / 2);
  return f.birds.map((b) => {
    const wob = Math.sin(t * 0.7 + b.ph) * 3;
    const cycle = (t * 0.35 + b.ph) % 1;                      // part of each few seconds a bird flaps, then glides
    const wing = cycle < 1 - b.glide ? Math.sin(t * 15 + b.ph) : 0;
    return { p: [cx + b.o[0] * breathe + wob, cy + b.o[1] * breathe - wob, f.c[2] + b.o[2] + Math.sin(t * 0.5 + b.ph) * 1.5],
      heading: heading + Math.sin(t * 0.9 + b.ph) * 0.15, wing };
  });
}

/** How many birds show at a sun's height (degrees): all by day, fewer at dusk, none at night. */
export function birdShare(el: number): number {
  return Math.max(0, Math.min(1, (el + 2) / 8));
}

/** The least screen px a metre at which birds show: further out they would be specks. */
export const BIRDS_FROM_PX_M = 2.0;

/** Draw one bird at screen (x, y), `s` screen px a metre, flying `hs` (radians on the screen), wings `wing`: the
 * illustrated map's bird, a "v" seen from the side whatever way it flies (seen from above, as the camera is, a bird
 * across the screen was a dash), its tips rising and falling with the beat; pale in the map's dark ink (a dark bird
 * alone was lost over the roofs and trees). */
export function drawBird(g: CanvasRenderingContext2D, x: number, y: number, s: number, hs: number, wing: number, colour: string, ink: string) {
  const span = Math.max(7, Math.min(22, 1.4 * s));          // a gull's or a pigeon's span, drawn a little large
  const half = span / 2, up = span * (0.22 + 0.22 * wing);    // the tips: up in a "v" when gliding, more or less with the beat
  const lean = Math.cos(hs) >= 0 ? 1 : -1;                    // the body a little ahead of the wings, the way it flies
  const path = () => {
    g.beginPath();
    g.moveTo(x - half, y - up);
    g.quadraticCurveTo(x - half * 0.45, y - up * 0.15 - span * 0.08, x + lean * span * 0.04, y);
    g.quadraticCurveTo(x + half * 0.45, y - up * 0.15 - span * 0.08, x + half, y - up);
  };
  const w = Math.max(1.5, span / 6);
  g.lineCap = "round"; g.lineJoin = "round";
  g.strokeStyle = ink; g.lineWidth = w + 2; path(); g.stroke();
  g.strokeStyle = colour; g.lineWidth = w; path(); g.stroke();
}
