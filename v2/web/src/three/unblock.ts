// A block's file as the graphics chip wants it (v2/three/world.py writes them): done in a worker (unpack.worker.ts), for it stopped the
// page while a view arrived.

export const VERTEX_BYTES = 44, TUFT_BYTES = 32;
export interface Tris { pos: Float32Array; nrm: Int16Array; col: Uint8Array; uv: Float32Array; meta: Uint8Array; ext: Float32Array; areas?: Float32Array }
export interface Tufts { c: Float32Array; rb: Float32Array; light: Uint8Array; dark: Uint8Array; id: Uint16Array; first: number }

/** VERTEX rows apart. bySize: the largest triangles first, and their areas (m squared), so that twigs can be left out from afar. */
export function tris(data: ArrayBuffer, bySize: boolean): Tris {
  const n = data.byteLength / VERTEX_BYTES, f = new Float32Array(data), s = new Int16Array(data), u = new Uint8Array(data);
  const pos = new Float32Array(n * 3), nrm = new Int16Array(n * 4), col = new Uint8Array(n * 4), uv = new Float32Array(n * 2), meta = new Uint8Array(n * 4), ext = new Float32Array(n * 2);
  let order: Uint32Array | null = null, areas: Float32Array | undefined;
  if (bySize) {
    const m = Math.floor(n / 3), area = new Float32Array(m);
    for (let i = 0; i < m; i++) {
      const o = i * 33, ax = f[o + 11] - f[o], ay = f[o + 12] - f[o + 1], az = f[o + 13] - f[o + 2], bx = f[o + 22] - f[o], by = f[o + 23] - f[o + 1], bz = f[o + 24] - f[o + 2];
      area[i] = Math.hypot(ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx) / 2;
    }
    order = new Uint32Array(m).map((_, i) => i).sort((x, y) => area[y] - area[x]);
    areas = new Float32Array(m).map((_, i) => area[order![i]]);
  }
  for (let i = 0; i < n; i++) {
    const from = order ? order[Math.floor(i / 3)] * 3 + i % 3 : i, F = from * 11, B = from * 44;
    pos[3 * i] = f[F]; pos[3 * i + 1] = f[F + 1]; pos[3 * i + 2] = f[F + 2];
    for (let k = 0; k < 4; k++) { nrm[4 * i + k] = s[from * 22 + 6 + k]; col[4 * i + k] = u[B + 20 + k]; meta[4 * i + k] = u[B + 32 + k]; }
    uv[2 * i] = f[F + 6]; uv[2 * i + 1] = f[F + 7]; ext[2 * i] = f[F + 9]; ext[2 * i + 1] = f[F + 10];
  }
  return { pos, nrm, col, uv, meta, ext, areas };
}

/** The crowns' insides and the whole crowns first, then the tufts in no order: from afar a share of them stands for all. */
export function tufts(data: ArrayBuffer): Tufts {
  const n = data.byteLength / TUFT_BYTES, f = new Float32Array(data), u = new Uint8Array(data), h = new Uint16Array(data);
  const c = new Float32Array(n * 3), rb = new Float32Array(n * 2), light = new Uint8Array(n * 4), dark = new Uint8Array(n * 4), id = new Uint16Array(n * 2);
  const order = new Uint32Array(n);
  let first = 0, last = n;
  for (let i = 0; i < n; i++) if (u[i * 32 + 23] === 2) order[--last] = i; else order[first++] = i;
  for (let i = n - 1, seed = 1; i > first; i--) {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    const j = first + seed % (i - first + 1), t = order[i];
    order[i] = order[j]; order[j] = t;
  }
  for (let o = 0; o < n; o++) {
    const i = order[o];
    c.set(f.subarray(i * 8, i * 8 + 3), o * 3); rb[2 * o] = f[i * 8 + 3]; rb[2 * o + 1] = f[i * 8 + 4];
    light.set(u.subarray(i * 32 + 20, i * 32 + 24), o * 4); dark.set(u.subarray(i * 32 + 24, i * 32 + 28), o * 4);
    id[2 * o] = h[i * 16 + 14]; id[2 * o + 1] = h[i * 16 + 15];
  }
  return { c, rb, light, dark, id, first };
}

export type Shape = "tris" | "twigs" | "tufts";
export function shape(kind: Shape, data: ArrayBuffer): Tris | Tufts { return kind === "tufts" ? tufts(data) : tris(data, kind === "twigs"); }
