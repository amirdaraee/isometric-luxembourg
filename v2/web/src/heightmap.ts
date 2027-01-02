/** The shadow height map's coarse tops (layer-09-light.md rule 2): for blocks of TOP_CELLS x TOP_CELLS cells, a
 * height nothing in the block reaches, and whether the block has a tree or a structure at all. The light pass asks
 * it before reading the cells themselves, so a ray in the air over everything near it costs one read a step instead
 * of eight, and one among buildings only costs five. It changes no shadow: a block's value is at least the highest
 * thing the cells read at any point in the block can give. */
export const TOP_CELLS = 4;

export interface Tops { data: Float32Array; width: number; height: number; zTop: number }

/** A, B: the height map's two RGBA textures (terrain cm low and high byte, building, tree top; tree bottom, structure
 * top, structure bottom, cover); units: building, tree, structure (m). A point's reading mixes the four cells around it
 * (terrain bilinear, tops averaged), which is never above the highest terrain plus the highest top among them; a
 * point in block I reads cells K*I - 1 to K*I + K, so each block also takes the row and column on either side. */
export function coarseTops(A: Uint8Array, B: Uint8Array, width: number, height: number, zbase: number,
                           units: [number, number, number], K = TOP_CELLS, cover = 0): Tops {
  const cw = Math.ceil(width / K), ch = Math.ceil(height / K);
  const maxT = new Float32Array(cw * ch).fill(-1e9), maxTop = new Float32Array(cw * ch), more = new Uint8Array(cw * ch);
  let tmax = -1e9;
  // a row of one block at a time: what is largest in it, and in its first and its last cell, which the blocks beside it read too
  const give = (o: number, T: number, b: number, t: number, s: number, second: number) => {
    const top = Math.max(b * units[0], t * units[1], s * units[2]);
    if (T > maxT[o]) maxT[o] = T;
    if (top > maxTop[o]) maxTop[o] = top;
    if (second) more[o] = 1;
  };
  for (let y = 0; y < height; y++) {
    const J = Math.floor(y / K), ry = y % K;
    const J0 = ry === 0 && J > 0 ? J - 1 : J, J1 = ry === K - 1 && J + 1 < ch ? J + 1 : J;
    for (let I = 0; I < cw; I++) {
      const from = I * K, to = Math.min(from + K, width);
      let mT = 0, mb = 0, mt = 0, ms = 0, second = 0, fT = 0, fb = 0, ft = 0, fs = 0, f2 = 0, T = 0, b = 0, t = 0, s = 0, two = 0;
      for (let x = from, i = (y * width + from) * 4; x < to; x++, i += 4) {
        T = A[i] + A[i + 1] * 256; b = A[i + 2]; t = A[i + 3]; s = B[i + 1];
        // a tree, a structure, or a building's cell that is not wholly covered (cover: the steps a cell's cover is
        // stored in, 0 for a map without it): its numbers are in B
        two = t > 0 || s > 0 || (cover > 0 && b > 0 && (B[i + 3] & 15) < cover) ? 1 : 0;
        if (T > mT) mT = T;
        if (b > mb) mb = b;
        if (t > mt) mt = t;
        if (s > ms) ms = s;
        second |= two;
        if (x === from) { fT = T; fb = b; ft = t; fs = s; f2 = two; }
      }
      if (mT > tmax) tmax = mT;
      for (let j = J0; j <= J1; j++) {
        const o = j * cw + I;
        give(o, mT, mb, mt, ms, second);
        if (I > 0) give(o - 1, fT, fb, ft, fs, f2);
        if (to - from === K && I + 1 < cw) give(o + 1, T, b, t, s, two);
      }
    }
  }
  const data = new Float32Array(cw * ch * 2);                  // per block: its top, and 1 where B has to be read
  for (let o = 0; o < cw * ch; o++) { data[o * 2] = zbase + maxT[o] / 100 + maxTop[o] + 0.01; data[o * 2 + 1] = more[o]; }
  return { data, width: cw, height: ch, zTop: zbase + tmax / 100 + 80 };
}

/** Layer 9. Fit the view and a margin for relief and incoming rays into four pages per axis.
 * A coarser level samples cell 0, stride, ... so its origin moves to keep the centres aligned. */
export function shadowRegion(width: number, height: number, side: number, cx: number, cy: number, span: number) {
  let stride = 1;
  while (span > 3 * side * stride && Math.max(width, height) > 4 * side * stride) stride *= 2;
  const axis = (length: number, centre: number) => {
    const size = Math.ceil(length / stride);
    const start = Math.max(0, Math.min(Math.round(centre / stride / side) - 2, Math.ceil(size / side) - 4)) * side;
    return [start, Math.min(size - start, 4 * side), size];
  };
  const [x, w, cols] = axis(width, cx), [y, h, rows] = axis(height, cy);
  return { stride, x, y, w, h, cols, rows, side };
}

/** The pages of a region that a box on the ground touches ([e0, n0, e1, n1] from the grid's corner, in its finest cells), as cells of
 *  the region [x0, y0, x1, y1]: what has to be there before the page opens; the rest comes after. */
export function pagesTouched(r: ReturnType<typeof shadowRegion>, box: ArrayLike<number>): [number, number, number, number] {
  const lo = (v: number, at: number, size: number) => Math.min(Math.max(0, Math.floor((v / r.stride - at - 2) / r.side)) * r.side, Math.floor((size - 1) / r.side) * r.side);
  const hi = (v: number, at: number, size: number) => Math.min(size, Math.max(1, Math.ceil((v / r.stride - at + 2) / r.side)) * r.side);
  return [lo(box[0], r.x, r.w), lo(box[1], r.y, r.h), hi(box[2], r.x, r.w), hi(box[3], r.y, r.h)];
}
/** Whether what is there (a key "region" or "region x0,y0,x1,y1": all of it, or those cells) has all of a rectangle of that region. */
export function covers(there: string | undefined, region: string, need: [number, number, number, number]): boolean {
  if (there === region) return true;
  if (!there?.startsWith(region + " ")) return false;
  const h = there.slice(region.length + 1).split(",").map(Number);
  return h[0] <= need[0] && h[1] <= need[1] && h[2] >= need[2] && h[3] >= need[3];
}
/** Cells of `bpp` bytes outside a rectangle take their nearest one's in it. */
export function fillOut(a: Uint8Array, w: number, h: number, bpp: number, [x0, y0, x1, y1]: [number, number, number, number]) {
  for (let j = y0; j < y1; j++) {
    const o = j * w * bpp;
    for (let i = 0; i < x0; i++) a.copyWithin(o + i * bpp, o + x0 * bpp, o + (x0 + 1) * bpp);
    for (let i = x1; i < w; i++) a.copyWithin(o + i * bpp, o + (x1 - 1) * bpp, o + x1 * bpp);
  }
  for (let j = 0; j < h; j++) if (j < y0 || j >= y1) { const s = (j < y0 ? y0 : y1 - 1) * w * bpp; a.copyWithin(j * w * bpp, s, s + w * bpp); }
}

/** `only`: the pages in this rectangle of it (pagesTouched); nothing stands in the others. */
export async function readRegion(r: ReturnType<typeof shadowRegion>, read: (path: string, rows: number) => Promise<Uint8Array | null>, only?: [number, number, number, number]) {
  const { x, y, w, h, side, stride } = r;
  const A = new Uint8Array(w * h * 4), B = new Uint8Array(A.length);
  const jobs = [];
  for (let j = 0; j < h; j += side) for (let i = 0; i < w; i += side) {
    if (only && (i < only[0] || j < only[1] || i >= only[2] || j >= only[3])) continue;
    const rows = Math.min(side, h - j), bytes = 4 * Math.min(side, w - i);
    for (const dst of [A, B]) {
      const file = `shadows/${stride}_${x + i}_${y + j}_${dst === A ? "a" : "b"}.bin`;
      jobs.push(read(file, rows).then(page => {
        if (page?.length !== rows * bytes) throw new Error(`Incomplete shadow page ${file}`);
        for (let k = 0; k < rows; k++) dst.set(page.subarray(k * bytes, (k + 1) * bytes), ((j + k) * w + i) * 4);
      }));
    }
  }
  await Promise.all(jobs);
  return { A, B };
}
