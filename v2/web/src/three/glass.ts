// The buildings of glass (v2/docs/specs/extras.md rule 12): what the block shader knows of them, and how it draws them.
/** A row of the extras' index: the building's number, its middle E, N, its foot z, a storey (m), its tone, its sides of glass (a bit each of 16). */
export type GlassRow = [number, number, number, number, number, number, number];

export const GLASS_W = 256;
/** Two texels a building, by its number: middle E, N (from the world's origin), foot z, storey; tone + 1 (0: no glass), sides. */
export function glassTable(rows: GlassRow[], origin: [number, number]): { data: Float32Array; h: number } {
  const most = rows.reduce((m, r) => Math.max(m, r[0]), 0), h = Math.floor((most * 2 + 1) / GLASS_W) + 1, data = new Float32Array(GLASS_W * h * 4);
  for (const [i, e, n, z, storey, tone, sides] of rows) data.set([e - origin[0], n - origin[1], z, storey, tone + 1, sides, 0, 0], i * 8);
  return { data, h };
}

/** A curtain wall: panes between thin posts, a band at each floor, the sky in the glass. c: its colour, if the wall is one. */
export const GLASS_GLSL = `
uniform highp sampler2D uGlass;
uniform vec2 uGlassAt;            // the world's origin, LUREF
bool curtain(vec2 en, float z, vec3 n, float number, inout vec3 c) {
  int at = int(number + 0.5) * 2, w = textureSize(uGlass, 0).x;
  ivec2 p = ivec2(at % w, at / w);
  if (abs(n.z) > 0.35 || p.y >= textureSize(uGlass, 0).y) return false;
  vec4 b = texelFetch(uGlass, p + ivec2(1, 0), 0);
  if (b.x < 0.5) return false;
  int side = int(floor(atan(n.y, n.x) / 0.39269908 + 16.5)) % 16;
  if (((int(b.y + 0.5) >> side) & 1) == 0) return false;
  vec4 a = texelFetch(uGlass, p, 0);
  vec2 t = normalize(vec2(-n.y, n.x));
  float u = dot(en - a.xy, t), v = z - a.z, fl = floor(v / a.w), px = max(uPx, 0.03), q = floor(u / 1.5);
  int k = int(b.x + 0.5) - 1;
  vec3 low = k == 0 ? vec3(0.10, 0.15, 0.24) : k == 1 ? vec3(0.13, 0.30, 0.52) : k == 2 ? vec3(0.16, 0.36, 0.38) : k == 3 ? vec3(0.27, 0.19, 0.15) : vec3(0.32, 0.45, 0.58);
  vec3 high = k == 0 ? vec3(0.27, 0.38, 0.54) : k == 1 ? vec3(0.42, 0.68, 0.90) : k == 2 ? vec3(0.52, 0.75, 0.71) : k == 3 ? vec3(0.60, 0.45, 0.34) : vec3(0.70, 0.82, 0.90);
  // the sky in it: lighter upwards, and clouds that lean across whole panes as a drawn reflection does
  float s = u + 0.55 * v + 40.0 * float(side), cloud = vnoise(s, v * 0.35, 13.0, 701.0);
  float sky = clamp(0.25 + 0.012 * v + 0.9 * smoothstep(0.52, 0.60, cloud) * 0.55 + 0.25 * smoothstep(0.66, 0.70, cloud), 0.0, 1.0);
  float near = 1.0 - smoothstep(0.35, 1.1, px);
  c = mix(low, high, sky) * (1.0 + near * 0.20 * (ihash(q, fl, 702.0) - 0.5));
  float post = cover(u, 1.5, 0.12, px), band = cover(v, a.w, 0.55, px);
  c = mix(c, low * 0.72, band * 0.75);
  c = mix(c, k == 4 || k == 2 ? vec3(0.86, 0.90, 0.92) : vec3(0.62, 0.70, 0.79), max(post * 0.55, cover(v - 0.28, a.w, 0.10, px) * 0.6));
  return true;
}
`;
