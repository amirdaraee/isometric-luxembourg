// What is added to a finished world without making it again (v2/docs/specs/extras.md): new blocks, and the world's own with something taken out.
import type { BlockInfo, WorldInfo } from "./world.ts";

export interface Extras { world: string; add: BlockInfo[]; far?: BlockInfo[]; replace: Record<string, { n: number; runs: [number, number][] }>; shares: Record<string, [number, number][]> }

const AT = "x/";
/** The world with the extras in it; as it is where they were made for another. */
export function withExtras(w: WorldInfo, x: Extras): WorldInfo {
  const own = (b: BlockInfo): BlockInfo => (x.replace[b.f] ? { ...b, ...x.replace[b.f], v: AT } : b), add = (b: BlockInfo): BlockInfo => ({ ...b, v: AT });
  return { ...w, shares: x.shares, blocks: [...w.blocks.map(own), ...x.add.map(add)],
    far: w.far && { ...w.far, blocks: w.far.blocks.map(own), more: (x.far ?? []).map(add) } };
}
