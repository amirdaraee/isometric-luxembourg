// The lamps that light what is round them (layer 10; LIGHTS_VS in gl/shaders.ts): street lamps and the lamps of
// the vehicles, as the twelve floats a lamp each the compositor draws. No drawing here: the list is tested in Node.

/** The lights of light.json (night.lights). */
export interface LightsConfig {
  lamp_reach_m: number; lamp_rgb: number[]; lamp: number;
  head_reach_m: number; head_cone_deg: number; head_height_m: number; head_rgb: number[]; head: number;
  tail_reach_m: number; tail_rgb: number[]; tail: number;
  blue_reach_m: number; blue_rgb: number[]; blue: number;
  /** the sun's elevation (deg) at which the lamps are fully on, and at which they are off */
  dusk_deg: [number, number];
  /** a cartoon's light: the steps a lamp's light falls off in, the share of it that is stepped, and how much of
   * the lamp's own colour shows on a dark surface (asphalt takes little light) */
  bands: number; banded: number; lift: number;
}

export const LIGHT_FLOATS = 12;
/** A vehicle's lamps (Vehicles.lamps). */
export const HEAD = 1, TAIL = 2, BLUE = 4;

/** How much of the lamps' light shows with the sun at elevation `el` (deg): 0 by day, 1 at night. */
export function duskFactor(L: LightsConfig, el: number): number {
  return Math.max(0, Math.min(1, (L.dusk_deg[1] - el) / (L.dusk_deg[1] - L.dusk_deg[0])));
}

/**
 * Appends the lamps of the vehicles to `out` from lamp `n` on and returns the new count. A vehicle's headlamps
 * are one cone ahead of its front, pointing a little down; its tail lamps a small red glow just behind it; a
 * vehicle on a call has a blue lamp over its roof, on for a quarter of a second and off for a quarter. `shown`
 * says whether a lamp at (x, y, z) reaching `reach` metres can light anything on the screen.
 */
export function vehicleLights(L: LightsConfig, veh: { count: number; inst: Float32Array; size: Float32Array; deep?: Uint8Array; lamps?: Uint8Array },
  sec: number, out: Float32Array, n: number, shown: (x: number, y: number, z: number, reach: number) => boolean = () => true): number {
  if (!veh.lamps) return n;
  const cone = Math.cos(L.head_cone_deg * Math.PI / 180), blueOn = Math.floor(sec * 4) % 2 === 0;
  const down = -0.06, q = Math.hypot(1, down);
  const put = (x: number, y: number, z: number, reach: number, dx: number, dy: number, dz: number, c: number, col: number[], k: number) => {
    if ((n + 1) * LIGHT_FLOATS > out.length) return;
    out.set([x, y, z, reach, dx, dy, dz, c, col[0], col[1], col[2], k], n * LIGHT_FLOATS); n++;
  };
  for (let i = 0; i < veh.count; i++) {
    const f = veh.lamps[i];
    if (!f || veh.deep?.[i]) continue;                       // in a tunnel past its portal: not drawn, and no light of it
    const x = veh.inst[i * 4], y = veh.inst[i * 4 + 1], z = veh.inst[i * 4 + 2], h = veh.inst[i * 4 + 3], half = veh.size[i * 4] / 2;
    if (!shown(x, y, z, L.head_reach_m + half)) continue;
    const c = Math.cos(h), s = Math.sin(h);
    if (f & HEAD) put(x + c * half, y + s * half, z + L.head_height_m, L.head_reach_m, c / q, s / q, down / q, cone, L.head_rgb, L.head);
    if (f & TAIL) put(x - c * (half + 0.3), y - s * (half + 0.3), z + 0.8, L.tail_reach_m, 0, 0, 0, -2, L.tail_rgb, L.tail);
    if (f & BLUE && blueOn) put(x, y, z + veh.size[i * 4 + 2] + 0.4, L.blue_reach_m, 0, 0, 0, -2, L.blue_rgb, L.blue);
  }
  return n;
}
