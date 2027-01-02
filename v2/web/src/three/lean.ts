// A world's index as it travels (v2/three/light_files.py index): written short there, written out here.
import type { BlockInfo, WorldInfo } from "./world.ts";

/** Blocks by column: hundredths of a metre, each corner less the one before, a box's far corner less its near one. */
export interface Columns { name: string; f: string[]; n: number[]; t: number[]; o: number[][]; lo: number[][]; hi: number[][]; runs?: [number, number][][]; sheets?: [number, number][][] }

export function rows(q: Columns): BlockInfo[] {
  let x = 0, y = 0;
  const m = (c: number[][], i: number): [number, number, number] => [Math.fround(c[0][i] / 100), Math.fround(c[1][i] / 100), Math.fround(c[2][i] / 100)];
  return q.f.map((f, i) => {
    x += q.o[0][i]; y += q.o[1][i];
    const hi = [0, 1, 2].map((a) => Math.fround((q.lo[a][i] + q.hi[a][i]) / 100)) as [number, number, number];
    return { f: q.name + f, o: [x, y], lo: m(q.lo, i), hi, n: q.n[i], runs: q.runs?.[i] ?? [[0, q.n[i]]], sheets: q.sheets?.[i] ?? [], t: q.t[i] } as BlockInfo;
  });
}

type Strip = [x: number, y: number, more: string, digits: string];
export function unstrips(q: Strip[]): Record<string, number> {
  const out: Record<string, number> = {};
  for (const [x, y, more, d] of q) for (let i = 0; i < d.length; i++) out[`${x}_${y + i}${more}`] = +d[i];
  return out;
}

/** The world of an index written out; as it is where it was not written short. */
export function unlean(w: WorldInfo): WorldInfo {
  const blocks = w.blocks as BlockInfo[] | Columns, { strips, ...plan } = w.plan as WorldInfo["plan"] & { strips?: Record<string, Strip[]> };
  return { ...w, blocks: Array.isArray(blocks) ? blocks : rows(blocks),
    plan: strips ? { ...plan, tiles: Object.fromEntries(Object.entries(strips).map(([z, s]) => [z, unstrips(s)])) } : w.plan };
}
