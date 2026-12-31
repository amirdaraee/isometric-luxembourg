// How sharp a device can draw the map (v2/docs/specs/three-viewer.md rule 17): screen pixels for each CSS pixel, a step fewer when the
// map does not keep up with the reader's hand. After the three.js forum's "Adaptive pixel ratio on phones": the time
// between pictures is judged by its slower quarter, over a window, and a step that did not help is undone for good.

export const SHARP = { step: 0.8, least: 1, window: 30, settle: 6, slow: 28, helps: 0.93, gap: 700 };

export class Sharpness {
  now: number;
  private top: number;
  private seen: number[] = [];
  private skip = SHARP.settle;
  private tried: { from: number; ms: number } | null = null;
  private closed = false;
  constructor(top: number, start = top) { this.top = top; this.now = Math.max(Math.min(SHARP.least, top), Math.min(top, start)); }
  /** ms: since the picture before, while the reader moves the map. The new sharpness if it changes now, else null. */
  feed(ms: number): number | null {
    if (this.closed) return null;
    if (ms > SHARP.gap) { this.seen = []; this.skip = SHARP.settle; return null; }       // (a rest, or a hidden tab)
    if (this.skip > 0) { this.skip--; return null; }
    this.seen.push(ms);
    if (this.seen.length < SHARP.window) return null;
    const p75 = this.seen.sort((a, b) => a - b)[Math.floor(SHARP.window * 0.75)], t = this.tried;
    this.seen = [];
    if (t && p75 > t.ms * SHARP.helps) { this.closed = true; return this.to(t.from); }  // (not the pixels are what is slow)
    this.tried = null;
    const least = Math.min(SHARP.least, this.top), down = this.now * SHARP.step, next = down < least * 1.1 ? least : down;
    if (p75 <= SHARP.slow || next >= this.now) return null;
    this.tried = { from: this.now, ms: p75 };
    return this.to(next);
  }
  private to(v: number) { this.skip = SHARP.settle; this.now = v; return v; }
}

/** A phone or a computer with little memory: less is kept beyond the view. */
export function small(): boolean {
  return (typeof matchMedia !== "undefined" && matchMedia("(pointer: coarse)").matches) || ((navigator as { deviceMemory?: number }).deviceMemory ?? 8) <= 4;
}
