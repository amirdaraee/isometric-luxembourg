// What stands in for a block that has not arrived (v2/docs/specs/three-viewer.md rule 17): its square of the block seen from
// afar, which is small and comes first. So nothing is missing while the map loads, and no square is drawn twice.

/** Metres a side of a near block and of a far one (v2/three/world.py BLOCK_M, city.py FAR_M): eight by eight squares. */
export const NEAR_M = 64, FAR_M = 512, SIDE = FAR_M / NEAR_M;

/** The far block a near one is in, and its square there, row by row from the south-west. o: the near block's corner. */
export function squareOf(o: ArrayLike<number>): { far: string; cell: number } {
  const i = Math.floor((o[0] + 1e-6) / FAR_M), j = Math.floor((o[1] + 1e-6) / FAR_M);
  const x = Math.floor((o[0] + 1e-6 - i * FAR_M) / NEAR_M), y = Math.floor((o[1] + 1e-6 - j * FAR_M) / NEAR_M);
  return { far: `${i}_${j}`, cell: y * SIDE + x };
}

/** The squares with a block that is not there yet, by far block: a bit each, in two numbers. */
export function waiting(blocks: { o: ArrayLike<number>; there: boolean }[]): Map<string, [number, number]> {
  const out = new Map<string, [number, number]>();
  for (const b of blocks) if (!b.there) {
    const { far, cell } = squareOf(b.o), m = out.get(far) ?? [0, 0];
    m[cell >> 5] = (m[cell >> 5] | (1 << (cell & 31))) >>> 0;
    out.set(far, m);
  }
  return out;
}
export function waits(m: [number, number] | undefined, cell: number): boolean { return !!m && ((m[cell >> 5] >>> (cell & 31)) & 1) === 1; }
