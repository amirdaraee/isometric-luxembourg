// The camera's heading (v2/config/camera.py "Heading"): 0 to 3 quarter turns counter-clockwise from the south-east
// camera. A heading turns the world by -90 degrees times it before heading 0's projection, so every sum is exact
// (the cosine and sine are 0 or 1): heading 0 is the map as it always was, to the last bit.
//
// The three.js viewer (three.html, v2/docs/specs/three-viewer.md) turns and tilts freely: there a heading may be any
// number of quarter turns, and the camera's elevation any angle (setTilt). The tiles' viewer never sets either.

export type Heading = 0 | 1 | 2 | 3;
export const HEADINGS: Heading[] = [0, 1, 2, 3];
const R2 = Math.SQRT1_2;

let tilt = 30, S = 0.5, C = Math.sqrt(3) / 2;
/** The camera's elevation (degrees; 90: straight down), for every sum here. */
export function setTilt(deg: number) {
  tilt = deg;
  [S, C] = deg === 30 ? [0.5, Math.sqrt(3) / 2] : [Math.sin(deg * Math.PI / 180), Math.cos(deg * Math.PI / 180)];
}
export function getTilt(): number { return tilt; }
/** sin and cos of it. */
export function tiltSC(): [number, number] { return [S, C]; }

/** cos and sin of the heading's quarter turns. */
export function headingCS(h: number): [number, number] {
  if (!Number.isInteger(h)) return [Math.cos(h * Math.PI / 2), Math.sin(h * Math.PI / 2)];
  return ([[1, 0], [0, 1], [-1, 0], [0, -1]] as [number, number][])[((h % 4) + 4) % 4];
}

/** A plan vector (E, N) as heading 0 sees it: turned by -90 degrees times the heading. */
export function turnIn(e: number, n: number, h: number): [number, number] {
  const [c, s] = headingCS(h);
  return [c * e + s * n, -s * e + c * n];
}

/** Back: a vector of heading 0's plan to the world's. */
export function turnOut(x: number, y: number, h: number): [number, number] {
  const [c, s] = headingCS(h);
  return [c * x - s * y, s * x + c * y];
}

/** Plan offsets from the origin (m) to the screen frame: u across the screen (right), f into it (forward). */
export function toUF(e: number, n: number, h: number): [number, number] {
  const [x, y] = turnIn(e, n, h);
  return [(x + y) * R2, (y - x) * R2];
}

/** Screen frame (u, f) to plan offsets from the origin. */
export function fromUF(u: number, f: number, h: number): [number, number] {
  return turnOut((u - f) * R2, (u + f) * R2, h);
}

/** The way the camera looks, along the ground (E, N; not of unit length: heading 0's (-R2 cos 30, R2 cos 30)). */
export function viewEN(h: number): [number, number] {
  return turnOut(-R2 * C, R2 * C, h);
}

/** The heading a turn leads to: dir +1 counter-clockwise (the map turns clockwise on the screen), -1 the other way;
 * headings the release does not have are passed over. */
export function nextHeading(h: number, dir: 1 | -1, have: readonly number[]): number {
  for (let k = 1; k <= 4; k++) {
    const n = (((h + dir * k) % 4) + 4) % 4;
    if (have.includes(n)) return n;
  }
  return h;
}

/** A local point (E, N from the origin, z) to map pixels and depth (m), for a camera's frame. */
export function project(e: number, n: number, z: number, h: number, frame: { sx0: number; sy1: number }, mpp: number): [number, number, number] {
  const [u, f] = toUF(e, n, h);
  const sy = f * S + z * C;
  return [(u - frame.sx0) / mpp, (frame.sy1 - sy) / mpp, f * C - z * S];
}

/** Map pixels and a depth (m) to the local point (E, N from the origin, z). */
export function unproject(mx: number, my: number, depth: number, h: number, frame: { sx0: number; sy1: number }, mpp: number): [number, number, number] {
  const u = frame.sx0 + mx * mpp, sy = frame.sy1 - my * mpp;
  const f = sy * S + depth * C, z = sy * C - depth * S;
  const [e, n] = fromUF(u, f, h);
  return [e, n, z];
}
