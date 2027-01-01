// What is added to a finished world without making it again (v2/docs/specs/extras.md): new blocks, and the world's own with something taken out.
import type { GlassRow } from "./glass.ts";
import type { BlockInfo, WorldInfo } from "./world.ts";

export interface Extras { world: string; add: BlockInfo[]; far?: BlockInfo[]; replace: Record<string, { n: number; runs: [number, number][] }>; shares: Record<string, [number, number][]>; glass?: GlassRow[]; concrete?: [number, number, number][] }

const AT = "x/";
/** The world with the extras in it; as it is where they were made for another. */
export function withExtras(w: WorldInfo, x: Extras): WorldInfo {
  const own = (b: BlockInfo): BlockInfo => (x.replace[b.f] ? { ...b, ...x.replace[b.f], v: AT } : b), add = (b: BlockInfo): BlockInfo => ({ ...b, v: AT });
  return { ...w, shares: x.shares, glass: x.glass, concrete: x.concrete, blocks: [...w.blocks.map(own), ...x.add.map(add)],
    far: w.far && { ...w.far, blocks: w.far.blocks.map(own), more: (x.far ?? []).map(add) } };
}

/** Whether shops and terraces have their people (v2/three/extras/shops.py): from eight to eleven at night, and not on snow or in rain. */
export function placesOpen(st: { hour: number; snow?: boolean; weather?: { rain: number; snowfall: number } | null }): boolean {
  return st.hour >= 8 && st.hour < 23 && !st.snow && !(st.weather && (st.weather.rain > 0 || st.weather.snowfall > 0));
}
