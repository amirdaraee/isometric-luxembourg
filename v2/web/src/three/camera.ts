// The three.js viewer's camera sums (v2/docs/specs/three-viewer.md rule 1), without a page: tested in camera.test.ts.
import { getTilt, headingCS, project, tiltSC, turnOut, unproject } from "../heading.ts";

const R2 = Math.SQRT1_2;
export type V3 = [number, number, number];
/** How far down the camera may look along the ground, and how far up it may stand (degrees above the horizon). */
export const TILT: [number, number] = [15, 89];
export const clampTilt = (t: number) => Math.max(TILT[0], Math.min(TILT[1], t));

/** The screen's right and up and the way the camera looks, in the world (E, N, up), now (heading, setTilt). */
export function axes(h: number): { right: V3; up: V3; fwd: V3 } {
  const [S, C] = tiltSC();
  const r = turnOut(R2, R2, h), f = turnOut(-R2, R2, h);
  return { right: [r[0], r[1], 0], up: [f[0] * S, f[1] * S, C], fwd: [f[0] * C, f[1] * C, -S] };
}

/** The depths (m) a box of the world can have at a heading and the tilt now: [nearest, furthest]. */
export function depthRange(lo: V3, hi: V3, h: number): [number, number] {
  const { fwd } = axes(h);
  let a = 0, b = 0;
  for (let i = 0; i < 3; i++) { a += Math.min(fwd[i] * lo[i], fwd[i] * hi[i]); b += Math.max(fwd[i] * lo[i], fwd[i] * hi[i]); }
  return [a, b];
}

/** The screen box of a world box, in map pixels: [x0, y0, x1, y1]. */
export function boxOnMap(lo: ArrayLike<number>, hi: ArrayLike<number>, h: number, frame: { sx0: number; sy1: number }, mpp: number): [number, number, number, number] {
  const out: [number, number, number, number] = [Infinity, Infinity, -Infinity, -Infinity];
  for (let i = 0; i < 8; i++) {
    const [x, y] = project(i & 1 ? hi[0] : lo[0], i & 2 ? hi[1] : lo[1], i & 4 ? hi[2] : lo[2], h, frame, mpp);
    out[0] = Math.min(out[0], x); out[1] = Math.min(out[1], y); out[2] = Math.max(out[2], x); out[3] = Math.max(out[3], y);
  }
  return out;
}

/** The box on the ground (E, N, m from the origin) of all the places between two heights that a view can show:
 * [e0, n0, e1, n1]. w, h: the view's size in map pixels. */
export function groundBox(cx: number, cy: number, w: number, h: number, z0: number, z1: number, heading: number, frame: { sx0: number; sy1: number }, mpp: number): [number, number, number, number] {
  const out: [number, number, number, number] = [Infinity, Infinity, -Infinity, -Infinity], [S, C] = tiltSC();
  for (let i = 0; i < 8; i++) {
    const x = cx + (i & 1 ? w : -w) / 2, y = cy + (i & 2 ? h : -h) / 2;
    const [e, n] = unproject(x, y, ((frame.sy1 - y * mpp) * C - (i & 4 ? z1 : z0)) / S, heading, frame, mpp);
    out[0] = Math.min(out[0], e); out[1] = Math.min(out[1], n); out[2] = Math.max(out[2], e); out[3] = Math.max(out[3], n);
  }
  return out;
}

/** The squares of a grid of `side` metres that a box touches, of those there are (names "i_j"). */
export function squaresIn(b: [number, number, number, number], side: number, names: string[]): string[] {
  const [i0, j0, i1, j1] = b.map((v) => Math.floor(v / side));
  return names.filter((name) => { const [i, j] = name.split("_").map(Number); return i >= i0 && i <= i1 && j >= j0 && j <= j1; });
}

/** A heading as 0 to 4, to a thousandth of a quarter turn (what the address keeps). */
export function wrapHeading(h: number): number {
  const w = +(((h % 4) + 4) % 4).toFixed(3);
  return w >= 4 ? 0 : w;
}

/** The nearest way round from one heading to another: a signed number of quarter turns, at most two. */
export function shortWay(from: number, to: number): number {
  const d = (((to - from) % 4) + 4) % 4;
  return d > 2 ? d - 4 : d;
}

/** What today's tiles are drawn at: heading 0, 30 degrees. */
export const FIRST = { heading: 0, tilt: 30 };
export const isFirst = (h: number) => wrapHeading(h) === 0 && getTilt() === FIRST.tilt;
export const cs = headingCS;
