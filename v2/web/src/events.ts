// Layer 13: the events of a day and their objects (v2/layers/events.py made the release's events.json). An event is
// on by its rule (calendar.ts) on the map's day, or because it was picked. Its objects are models standing on the
// ground: the compositor draws them into the same buffers as the tiles.

import { ruleOn, type Day } from "./calendar.ts";
import type { ModelInfo } from "./vehicles.ts";

export interface EventInfo {
  id: string; name: string; rule: string; season: string | null; hour: number | null; note: string;
  places: { name: string; e: number; n: number; objects: number }[];
  /** [model, e, n, z, heading (radians from east), colour (an index into the model's colours, -1: its own), scale] */
  objects: number[][];
}

/** The events on: the picked one alone, or those whose rule holds that day. */
export function eventsOn(events: EventInfo[], d: Day, picked: string | null): EventInfo[] {
  if (picked) return events.filter((e) => e.id === picked);
  return events.filter((e) => ruleOn(e.rule, d));
}

/** The objects of those events as the compositor takes them: eight floats an instance (local E, N, z, heading;
 * r, g, b, scale) in runs of one model, and a key that says what stands (the kept shadows fall on them). */
export function instances(on: EventInfo[], models: ModelInfo[], origin: [number, number]):
  { inst: Float32Array; runs: [number, number, number][]; key: string } {
  const rows = on.flatMap((e) => e.objects).filter((o) => o[0] >= 0 && o[0] < models.length).sort((a, b) => a[0] - b[0]);
  const inst = new Float32Array(rows.length * 8);
  const runs: [number, number, number][] = [];
  rows.forEach((o, i) => {
    const [m, e, n, z, h, col, scale] = o;
    const c = col >= 0 ? models[m].colours[col % Math.max(models[m].colours.length, 1)] : null;
    inst.set([e - origin[0], n - origin[1], z, h, c ? c[0] / 255 : 1, c ? c[1] / 255 : 1, c ? c[2] / 255 : 1, scale || 1], i * 8);
    const last = runs[runs.length - 1];
    if (last && last[0] === m) last[2]++; else runs.push([m, i, 1]);
  });
  return { inst, runs, key: on.map((e) => e.id).join(",") };
}
