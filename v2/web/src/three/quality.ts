// How sharp the map is drawn (v2/docs/specs/three-viewer.md rule 17): screen pixels for each CSS pixel. A picture has a most, whatever
// the window: most of its cost is by the pixel. While the reader moves the map it has fewer, as many as the device keeps up with, and all
// of them again once it rests (as Google's model-viewer does).

export const SHARP = { pixels: 3.6e6, first: 0.75, least: 0.45, window: 10, slow: 24, quick: 13, stuck: 45, gap: 400, restMs: 220 };

/** The most a picture of this size (CSS px) may have. */
export function stillSharpness(dpr: number, w: number, h: number): number { return Math.min(dpr, 2, Math.sqrt(SHARP.pixels / Math.max(1, w * h))); }

export class Sharpness {
  /** While it moves, as a share of the still picture's. */
  share: number;
  private next: number;
  private seen: number[] = [];
  private movedAt = -Infinity;
  private last = -Infinity;
  still: number;
  constructor(still: number, share = SHARP.first) { this.still = still; this.share = this.next = Math.min(1, Math.max(SHARP.least, share)); }
  /** At each turn of the page's loop: t (ms), whether the view has moved since the last. The sharpness to draw with now. */
  at(t: number, moved: boolean): number {
    if (moved) {
      if (t - this.movedAt > SHARP.restMs) { this.share = this.next; this.seen = []; } else this.feed(t - this.last);
      this.movedAt = this.last = t;
    }
    return t - this.movedAt < SHARP.restMs ? this.still * this.share : this.still;
  }
  /** What it found is for the next move: a change in the midst of one is seen. Only a device far behind changes at once. */
  private feed(ms: number) {
    if (ms > SHARP.gap) return;
    this.seen.push(ms);
    if (this.seen.length < SHARP.window) return;
    const m = this.seen.sort((a, b) => a - b)[SHARP.window >> 1];
    this.seen = [];
    if (m > SHARP.slow) this.next = Math.max(SHARP.least, this.share * (m > SHARP.stuck ? 0.7 : 0.87));
    else if (m < SHARP.quick) this.next = Math.min(1, this.share * 1.1);
    if (m > SHARP.stuck) this.share = this.next;
  }
}

/** A phone or a computer with little memory: less is kept beyond the view. */
export function small(): boolean {
  return (typeof matchMedia !== "undefined" && matchMedia("(pointer: coarse)").matches) || ((navigator as { deviceMemory?: number }).deviceMemory ?? 8) <= 4;
}

/** Whether the computer says it has 16 GB or more; where the browser does not say (or says 8 at most), it is taken for less. */
export function roomy(): boolean { return ((navigator as { deviceMemory?: number }).deviceMemory ?? 8) >= 16; }

/** Of how many areas the heights and the shadows' map are kept, the one in view among them. */
export const KEPT_AREAS = small() ? 2 : 4;
