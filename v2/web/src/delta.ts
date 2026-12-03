/** Undo the per-byte row delta of pack_bin (v2/layers/common.py), in place. */
export function undelta(b: Uint8Array, rows: number, bpp: number): Uint8Array {
  const stride = b.length / rows;
  for (let r = 0; r < rows; r++) {
    const o = r * stride;
    for (let i = o + bpp; i < o + stride; i++) b[i] = (b[i] + b[i - bpp]) & 255;
  }
  return b;
}
