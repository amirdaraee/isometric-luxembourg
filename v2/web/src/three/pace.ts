// How often what moves by itself (traffic, water, rain, lights) is drawn (v2/docs/specs/three-viewer.md rule 16). What
// the reader does is always drawn at once; this is only for the rest, which else keeps a laptop's fans running.

const S = 1000;
/** Twenty pictures a second while the map is in use, twelve when it is only looked at, none when it is left alone. */
export const PACE = { used: 50, watched: 83, watchedAfter: 8 * S, restAfter: 45 * S };
/** Under this scale (screen px per map px) a car is smaller than a pixel: no traffic and no waves are drawn. */
export const MOVES_FROM = 0.03;

/** Milliseconds between two such pictures, by the time since the reader last did something; Infinity: at rest. */
export function paceAt(idle: number): number {
  return idle >= PACE.restAfter ? Infinity : idle >= PACE.watchedAfter ? PACE.watched : PACE.used;
}

/** The page's own clock, which stands while the map is at rest: what moves goes on where it stopped. */
export class Pace {
  private touched: number;
  private last: number;
  private stood = 0;
  /** Left alone for so long that nothing moves. */
  resting(t: number): boolean { return paceAt(t - this.touched) === Infinity; }
  constructor(t: number) { this.touched = this.last = t; }
  touch(t: number) { this.touched = t; }
  /** Whether what moves is due at t; if so, the seconds since it last was (at most a tenth). */
  due(t: number): number | null {
    const gap = t - this.last, every = paceAt(t - this.touched);
    // (a screen's pictures come every 8 or 16 ms, never exactly: 2 ms early is on time)
    if (gap < every - 2) return null;
    // (what it stood beyond a slow picture's length was rest, or a hidden tab)
    if (gap > S) this.stood += gap;
    this.last = t;
    return Math.min(gap / S, 0.1);
  }
  /** t without the time at rest. */
  clock(t: number) { return t - this.stood; }
}
