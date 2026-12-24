// The map's art style (the owner, 24 Dec 2026, of six directions: "sunny poster and blue hour for the night"):
// a travel poster in a few printing inks while the sun is up, the blue hour with lit windows and lamps once it is
// down, and one passing into the other through dusk. Spec: v2/docs/specs/art-style.md.
//
// It is made here, from the same layers as the plain light: the sun's place, the cast shadows, the seasons and the
// weather are the light pass's own. ?off=style shows the plain look, which the checks measure.
import { CAM_GLSL, LIGHT_CUT_FS, LIGHT_FS, OCT_GLSL, VIEW_GLSL, WIN_VS, WORLD_GLSL } from "./shaders.ts";

/** How much of the poster shows at a sun elevation (degrees): 1 by day, 0 at night. */
export function posterShare(el: number): number {
  const t = Math.max(0, Math.min(1, el / 9));
  return t * t * (3 - 2 * t);
}

/** A wall's two inks, in the sun and out of it, by the family of its real colour: a street of white, sandstone,
 * ochre and grey houses stays one of different houses, whichever way the sun stands (24 Dec 2026: with one pair
 * for all of them a view against the sun was all red, and one with it all cream). */
export const WALLS = {
  white: [[254, 243, 219], [230, 136, 102]], cream: [[252, 224, 166], [212, 96, 64]], sand: [[245, 190, 118], [180, 70, 56]],
  ochre: [[238, 150, 66], [158, 58, 54]], brick: [[212, 92, 62], [124, 44, 58]], grey: [[206, 210, 184], [142, 100, 116]],
  dark: [[120, 146, 142], [58, 78, 100]], blue: [[150, 194, 190], [58, 112, 126]],
} as const;

/** The family of a wall's colour (0 to 1 each channel): the shader's rule (wallInk), here for its test. */
export function wallFamily(r: number, g: number, b: number): keyof typeof WALLS {
  const mx = Math.max(r, g, b), sat = (mx - Math.min(r, g, b)) / Math.max(mx, 0.01), l = 0.3 * r + 0.59 * g + 0.11 * b;
  if (b > r + 0.03 && sat > 0.07) return l < 0.45 ? "dark" : "blue";
  if (sat > 0.45) return g < 0.6 * r ? "brick" : "ochre";
  if (sat > 0.3 && g < 0.7 * r) return "brick";
  if (l < 0.5) return "dark";
  if (sat > 0.16) return "sand";
  if (l > 0.775) return sat > 0.075 ? "cream" : "white";
  return sat > 0.09 ? "cream" : "grey";
}

/** The style's inks (sRGB), by what they print. Each row goes from the darkest to the lightest. */
export const INKS = {
  wall: [[20, 42, 66], [34, 84, 100], [214, 96, 62], [240, 166, 84], [252, 226, 170]],
  roof: [[20, 42, 66], [26, 66, 86], [38, 104, 112], [62, 134, 134]],
  roofWarm: [[140, 62, 58], [214, 96, 62]],
  tree: [[16, 50, 60], [30, 92, 84], [106, 142, 78], [222, 178, 86]],
  autumn: [[52, 40, 60], [140, 62, 58], [214, 96, 62], [240, 176, 84]],
  ground: [[26, 52, 76], [34, 84, 100], [236, 176, 108], [250, 214, 150]],
  rock: [[52, 62, 88], [112, 84, 92], [206, 128, 84], [238, 178, 112], [250, 214, 150]],
  green: [[30, 92, 84], [158, 172, 88]],
  water: [[28, 76, 98], [66, 146, 152], [150, 200, 184]],
  snow: [[112, 156, 176], [253, 243, 222]],
  glass: [26, 66, 86], lamplit: [252, 206, 112], trunk: [84, 58, 62], ink: [20, 42, 66],
  nightCool: [48, 62, 128], nightDusk: [128, 104, 168], nightInk: [12, 12, 34], nightWarm: [255, 190, 88],
  sunsetCool: [96, 84, 150], sunsetDusk: [226, 144, 146],
} as const;

const v3 = (c: readonly number[]) => `vec3(${c.map((v) => (v / 255).toFixed(4)).join(", ")})`;
/** A row of inks as nested steps of v: at[i] is where ink i + 1 begins. */
const steps = (row: readonly (readonly number[])[], at: number[]) =>
  row.slice(1).reduce((s, c, i) => `(v > ${at[i].toFixed(3)} ? ${v3(c)} : ${s})`, v3(row[0]));

function swap(src: string, from: string, to: string): string {
  if (!src.includes(from)) throw new Error("shader text not found: " + from);
  return src.replace(from, to);
}

const pair = (k: keyof typeof WALLS) => `(sun ? ${v3(WALLS[k][0])} : ${v3(WALLS[k][1])})`;

const STYLE_GLSL = `
uniform float uPoster;         // how much of the poster shows (1 day, 0 night)
uniform sampler2D uWinMask;    // the windows: 0 none, else 0.25, and 0.25 more where one is lit by day, 0.5 where by night
float lumOf(vec3 c) { return dot(c, vec3(0.30, 0.59, 0.11)); }
// a surface's one colour: its neighbours' of the same surface, those near its own tone
vec3 flatColour(ivec2 fc, vec3 c0, int layer, vec3 n) {
  vec3 s = c0; float w = 1.0, l0 = lumOf(c0);
  for (int i = 0; i < 10; i++) {
    float a = float(i) * 2.39996, r = 1.5 + 0.75 * float(i);
    ivec2 q = clamp(fc + ivec2(vec2(cos(a), sin(a)) * r), ivec2(0), ivec2(uSize) - 1);
    vec4 al = texelFetch(uAlbedo, q, 0);
    if (int(floor(al.a * 255.0 + 0.5)) != layer || abs(lumOf(al.rgb) - l0) > 0.13) continue;
    if (dot(octDecode(texelFetch(uNormal, q, 0).rg), n) < 0.985) continue;
    s += al.rgb; w += 1.0;
  }
  return s / w;
}
// a wall's ink by the family of its real colour (wallFamily)
vec3 wallInk(vec3 c, bool sun) {
  float mx = max(c.r, max(c.g, c.b)), sat = (mx - min(c.r, min(c.g, c.b))) / max(mx, 0.01), l = lumOf(c);
  if (c.b > c.r + 0.03 && sat > 0.07) return l < 0.45 ? ${pair("dark")} : ${pair("blue")};
  if (sat > 0.45) return c.g < 0.6 * c.r ? ${pair("brick")} : ${pair("ochre")};
  if (sat > 0.3 && c.g < 0.7 * c.r) return ${pair("brick")};
  if (l < 0.5) return ${pair("dark")};
  if (sat > 0.16) return ${pair("sand")};
  if (l > 0.775) return sat > 0.075 ? ${pair("cream")} : ${pair("white")};
  return sat > 0.09 ? ${pair("cream")} : ${pair("grey")};
}
// how closed in a point is: what stands over its own plane close by
float closedIn(ivec2 fc, vec3 P, vec3 n) {
  float o = 0.0, pxm = uView.z / uMpp;
  for (int i = 0; i < 16; i++) {
    float a = float(i) * 2.39996, m = i < 7 ? 0.35 + 0.18 * float(i) : 1.4 + 0.5 * float(i - 7);
    vec2 d = vec2(cos(a), sin(a)) * min(m * pxm, 90.0);
    ivec2 q = clamp(fc + ivec2(d), ivec2(0), ivec2(uSize) - 1);
    float z = texelFetch(uDepth, q, 0).r;
    if (z >= 1.0) continue;
    vec3 v = worldAt(vec2(q) + 0.5, z) - P;
    float len = length(v);
    o += smoothstep(0.12, 0.6, dot(v, n) / max(len, 0.3)) * (1.0 - smoothstep(3.0, 7.0, len));
  }
  return clamp(o / 16.0 * 1.5, 0.0, 1.0);
}
`;

const STYLE_MAIN = `
  {
    float win = texelFetch(uWinMask, fc, 0).r;
    vec3 F = flatColour(fc, alb.rgb, layer, n);
    bool roof = (layer == 5 || layer == 6) && abs(n.z) > 0.2;      // a steep mansard is a roof too
    float la = lumOf(alb.rgb);
    bool glass = layer == 5 && win > 0.1 && (alb.b > alb.r + 0.05 || la < 0.32);
    // lying ground takes the light of a level: under a low sun its hollows would be blotches
    float ndl = layer >= 1 && layer <= 4 && n.z > 0.7 ? mix(dot(n, sv), sv.z, 0.85) : dot(n, sv);
    float castS = sh * (1.0 - 0.8 * uWeather.x);
    float sunlit = layer == 7 ? smoothstep(-0.15, 0.55, ndl) * (1.0 - 0.55 * castS) : (ndl > 0.06 ? 1.0 : 0.0) * (1.0 - castS);
    // the last flecks of a setting sun between the houses are specks, not light: the ground goes out as one
    if (layer >= 1 && layer <= 4) sunlit *= smoothstep(5.0, 10.0, uSun.w);
    vec3 poster = vec3(0.0), night = vec3(0.0);
    if (uPoster > 0.0) {
      float lf = lumOf(F);
      float v = (roof ? clamp(lf, 0.28, 0.6) : lf) * (sunlit > 0.5 ? 1.04 : 0.42);
      if (snowy) poster = sunlit > 0.5 ? ${v3(INKS.snow[1])} : ${v3(INKS.snow[0])};
      else if (crown) {
        v = 0.2 + 0.42 * sunlit;
        poster = uSeasonTree.r > 1.3 && k != 3 ? ${steps(INKS.autumn, [0.24, 0.4, 0.57])} : ${steps(INKS.tree, [0.24, 0.4, 0.57])};
      } else if (layer == 7) poster = ${v3(INKS.trunk)} * (sunlit > 0.4 ? 1.25 : 0.8);
      else if (layer == 3) {
        float s = lumOf(c) / max(la, 0.05);
        poster = sunlit < 0.5 ? ${v3(INKS.water[0])} : (s > 1.07 ? ${v3(INKS.water[2])} : ${v3(INKS.water[1])});
      } else if (layer <= 4 && n.z < 0.62) {
        // rock: its own beds and clefts carry it, softly lit, so a cliff is stone and not a sheet with holes
        float s = smoothstep(-0.25, 0.7, dot(n, sv)) * (1.0 - castS);
        v = (lf + 2.2 * (la - lf)) * (0.42 + 0.66 * s) + 0.10 * (wNoise(vec2(dot(P.xy, vec2(0.7, 0.7)) * 0.11, P.z * 0.55)) - 0.5);
        poster = ${steps(INKS.rock, [0.2, 0.32, 0.50, 0.655])};
      } else if (green) poster = sunlit > 0.5 ? ${v3(INKS.green[1])} : ${v3(INKS.green[0])};
      else if (glass) poster = sunlit < 0.5 && mod(floor(win * 4.0 + 0.5) - 1.0, 2.0) > 0.5 ? ${v3(INKS.lamplit)} : ${v3(INKS.glass)};
      else if (roof && F.r > F.b + 0.16) poster = sunlit > 0.5 ? ${v3(INKS.roofWarm[1])} : ${v3(INKS.roofWarm[0])};
      else if (roof) poster = sunlit > 0.5      // softly from ink to ink: a roof's courses would flicker between two
        ? mix(${v3(INKS.roof[2])}, ${v3(INKS.roof[3])}, smoothstep(0.36, 0.62, v)) : mix(${v3(INKS.roof[0])}, ${v3(INKS.roof[1])}, smoothstep(0.08, 0.20, v));
      else if (layer <= 4) poster = ${steps(INKS.ground, [0.2, 0.33, 0.44])};
      else if (layer >= 8) {
        // a thing of its own colour (a car, a parasol, a stall): the ink nearest its hue, a shade darker out of the sun
        float mx = max(c.r, max(c.g, c.b)), mn = min(c.r, min(c.g, c.b)), sa = (mx - mn) / max(mx, 0.01);
        poster = mx < 0.3 ? ${v3(INKS.ink)}
          : sa < 0.22 ? (lumOf(c) > 0.55 ? ${v3([253, 240, 212])} : ${v3([92, 132, 142])})
          : c.r >= c.g && c.r >= c.b ? (c.g > 0.62 * c.r ? ${v3(INKS.wall[3])} : ${v3(INKS.wall[2])})
          : c.g > c.b ? ${v3(INKS.tree[2])} : ${v3(INKS.roof[3])};
        if (sunlit < 0.5 || n.z < 0.5 && ndl < 0.3) poster *= vec3(0.76, 0.66, 0.72);
        else if (ndl < 0.72) poster *= vec3(0.90, 0.85, 0.86);          // a canvas's far side
      } else poster = lf < 0.24 ? ${v3(INKS.ink)} : wallInk(F, sunlit > 0.5);
      // a low sun prints everything warmer; rain and cloud take a little of the colour out
      poster *= mix(vec3(1.0, 0.86, 0.76), vec3(1.0), smoothstep(2.0, 14.0, uSun.w));
      poster = mix(poster, vec3(lumOf(poster)) * vec3(0.94, 1.0, 1.04), 0.28 * uWeather.x);
    }
    if (uPoster < 1.0) {
      vec3 s = snowy ? c : clamp(mix(vec3(lumOf(alb.rgb)), crown || green ? c : mix(alb.rgb, F, 0.5), 1.25), 0.0, 1.0);
      float rose = smoothstep(-7.0, 1.0, uSun.w);      // the sky just after the sun has gone
      vec2 sky = turnOut(vec2(0.5, -0.45));
      float face = 0.35 + 0.65 * clamp(dot(n, vec3(sky, 0.55)), 0.0, 1.0);
      night = s * mix(mix(${v3(INKS.nightCool)}, ${v3(INKS.sunsetCool)}, rose), mix(${v3(INKS.nightDusk)}, ${v3(INKS.sunsetDusk)}, rose), face) * (1.0 - 0.55 * closedIn(fc, P, n));
      if (glass && win > 0.7) night = mix(night, ${v3(INKS.nightWarm)} * (0.8 + 0.35 * la), 0.96);
      night = mix(night, night * night * (3.0 - 2.0 * night), 0.25) * 1.1;
    }
    lit = mix(night, poster, uPoster);
  }
`;

/** A light pass (LIGHT_FS or its cutaway form) that paints the style. */
function styled(src: string): string {
  return swap(swap(src, "void main() {", STYLE_GLSL + "\nvoid main() {"),
    "  // a model's lamps (v2/layers/models.py CLASSES)", STYLE_MAIN + "  // a model's lamps (v2/layers/models.py CLASSES)");
}
export const STYLE_LIGHT_FS = styled(LIGHT_FS);
export const STYLE_LIGHT_CUT_FS = styled(LIGHT_CUT_FS);

/** The windows as a mask over the frame: every window, with whether it is lit at this hour (as the night's windows
 * are, WIN_VS) and whether it is one of those the poster lights in the shade. */
export const WINMASK_VS = swap(swap(swap(WIN_VS,
  "out vec2 vUV;", "out vec2 vUV;\nflat out float vMask;"),
  "  if (r > share || code > 15.5) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }",
  "  vMask = 0.25 + (hash(id + 0.37) < 0.45 && !church ? 0.25 : 0.0) + (r <= share && code < 15.5 && !church ? 0.5 : 0.0);"),
  "if (church) { r = uGrow > 0.0 ? 2.0 : hash", "if (church) { r = hash");
export const WINMASK_FS = `#version 300 es
precision highp float;
flat in float vMask;
out vec4 oColor;
void main() { oColor = vec4(vMask, 0.0, 0.0, 1.0); }`;

/** Lines and air: the outline in the style's ink, the edges of the ground's parts, fog. In alpha: what shines
 * (lit windows, lamps), for the glow. */
export const STYLE_LOOK_FS = `#version 300 es
precision highp float;
precision highp int;
uniform sampler2D uLit;
uniform sampler2D uNormal;
uniform highp sampler2D uDepth;
uniform sampler2D uAlbedo;
${CAM_GLSL}
${OCT_GLSL}
${VIEW_GLSL}
${WORLD_GLSL}
uniform float uPoster;
uniform float uGlow;       // how much the night's lights glow
uniform vec4 uInkK;        // depth of a silhouette (m), least by the pixel's size (m), crease cosine, the lines' strength
uniform float uInkW;       // a line's width (device px, 1 or 2)
uniform vec4 uFog;
uniform vec2 uFogGrey;
uniform float uLimbInk;
out vec4 oColor;
int layAt(ivec2 q) { return int(floor(texelFetch(uAlbedo, q, 0).a * 255.0 + 0.5)); }
int kAt(ivec2 q) { return int(floor(texelFetch(uNormal, q, 0).b * 255.0 + 0.5)); }
float dAt(ivec2 p) {
  float d01 = texelFetch(uDepth, p, 0).r;
  return d01 >= 1.0 ? 1e9 : (uDepthRange.x + d01 * (uDepthRange.y - uDepthRange.x)) / 100.0;
}
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy);
  vec3 c = texelFetch(uLit, p, 0).rgb;
  float d = dAt(p), shine = 0.0;
  int lay = layAt(p), k = kAt(p);
  float line = 0.0;
  if (d < 1e8) {
    vec3 n = octDecode(texelFetch(uNormal, p, 0).rg);
    float cut = max(uInkK.x, uInkK.y);
    bool leafy = lay == 7;
    float sil = leafy ? mix(0.6, 0.45, uPoster) : mix(0.92, 0.88, uPoster);
    int w = uInkW > 1.5 ? 2 : 1;
    for (int i = 0; i < 4; i++) {
      ivec2 e = i == 0 ? ivec2(1, 0) : i == 1 ? ivec2(-1, 0) : i == 2 ? ivec2(0, 1) : ivec2(0, -1);
      ivec2 q = p + e;
      float dq = dAt(q);
      int lq = layAt(q);
      if (dq - d > cut || (w > 1 && dAt(p + 2 * e) - d > cut)) line = max(line, sil);
      if (lay >= 8 && dq >= d && lq != lay) line = max(line, 0.9);
      if (i == 0 || i == 2) {
        if ((lay == 5 || lay == 6 || lay == 9) && dq < 1e8 && abs(dq - d) < uInkK.x
            && dot(n, octDecode(texelFetch(uNormal, q, 0).rg)) < uInkK.z) line = max(line, 0.55);
        // where one thing ends on another: a house on the pavement, a kerb, a bank
        if (lq != lay && lq != 7 && lay != 7 && lay < 8 && lq < 8 && dq < 1e8) line = max(line, lay <= 4 && lq <= 4 ? 0.5 : 0.75);
      }
    }
    if (lay >= 8 && (k == 6 || k == 7)) line = 0.0;       // a lamp's glass is light, not a thing with an outline
    shine = uGlow * smoothstep(0.62, 0.85, c.r) * smoothstep(0.18, 0.4, c.r - c.b);
  }
  vec3 ink = mix(${v3(INKS.nightInk)}, ${v3(INKS.ink)}, uPoster);
  if (uLimbInk > 0.0 && lay == 7 && (k < 1 || k > 4)) ink = c * uLimbInk;
  c = mix(c, ink, line * uInkK.w);
  if (uFog.x > 0.0 && d < 1e8) {
    float z = worldAt(gl_FragCoord.xy, texelFetch(uDepth, p, 0).r).z;
    float f = uFog.x * (0.25 + 0.65 * (1.0 - smoothstep(uFog.z, uFog.w, z)));
    c = mix(c, mix(vec3(0.20, 0.20, 0.34), vec3(0.98, 0.90, 0.76), uPoster), clamp(f, 0.0, 0.85));
  }
  oColor = vec4(c, shine * (1.0 - line));
}`;

/** One way of the blur (a quarter of the frame's size each way). */
export const BLUR_FS = `#version 300 es
precision highp float;
uniform sampler2D uSrc;
uniform vec2 uStep;        // one step, in the source's texture coordinates
uniform vec2 uOut;         // the target's size (px)
out vec4 oColor;
void main() {
  vec2 uv = gl_FragCoord.xy / uOut;
  vec4 s = vec4(0.0); float w = 0.0;
  for (int i = -6; i <= 6; i++) { float g = exp(-float(i * i) / 14.0); s += texture(uSrc, uv + uStep * float(i)) * g; w += g; }
  oColor = s / w;
}`;

/** To the canvas: the edges smoothed, the night's glow and its soft top and foot (a miniature's lens), the
 * poster's print: paper through the ink, a warmer sky end. */
export const STYLE_POST_FS = `#version 300 es
precision highp float;
precision highp int;
uniform sampler2D uSrc;
uniform sampler2D uBlur;
${VIEW_GLSL}
uniform float uPoster;
uniform float uLens;       // the lens's strength (0: none)
uniform float uDpr;
out vec4 oColor;
float lum(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }
// (whole numbers: a map pixel's place is too big a number for a hash of fractions, which drew a grid of specks)
float h21(vec2 p) { uvec2 q = uvec2(ivec2(p)) * uvec2(1597334673u, 3812015801u); uint n = (q.x ^ q.y) * 1597334673u; return float(n >> 8) / 16777216.0; }
float grain(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x), mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x), f.y); }
void main() {
  vec2 px = 1.0 / uSize, uv = gl_FragCoord.xy * px;
  vec3 c = texture(uSrc, uv).rgb;
  // smooth a stair: along the edge, half a pixel either way
  float a = lum(texture(uSrc, uv + px * vec2(-1.0, -1.0)).rgb), b = lum(texture(uSrc, uv + px * vec2(1.0, -1.0)).rgb);
  float e = lum(texture(uSrc, uv + px * vec2(-1.0, 1.0)).rgb), f = lum(texture(uSrc, uv + px).rgb), m = lum(c);
  float lo = min(m, min(min(a, b), min(e, f))), hi = max(m, max(max(a, b), max(e, f)));
  if (hi - lo > 0.09) {
    vec2 dir = vec2((e + f) - (a + b), (a + e) - (b + f));
    dir /= max(min(abs(dir.x), abs(dir.y)) + 0.03, 1e-3);
    dir = clamp(dir, -6.0, 6.0) * px;
    vec3 r1 = 0.5 * (texture(uSrc, uv + dir * -0.1667).rgb + texture(uSrc, uv + dir * 0.1667).rgb);
    vec3 r2 = r1 * 0.5 + 0.25 * (texture(uSrc, uv - dir * 0.5).rgb + texture(uSrc, uv + dir * 0.5).rgb);
    float l2 = lum(r2);
    c = l2 < lo || l2 > hi ? r1 : r2;
  }
  vec4 bl = texture(uBlur, uv);
  float t = uLens * smoothstep(0.26, 0.56, abs(uv.y - 0.47));
  c = mix(c, bl.rgb, t);
  c += vec3(1.0, 0.62, 0.28) * bl.a * 0.32;
  if (uPoster > 0.0) {
    // the paper's grain keeps its place on the map
    vec2 g = (uView.xy * uView.z + vec2(gl_FragCoord.x, uSize.y - gl_FragCoord.y)) / uDpr;
    c = mix(c, vec3(0.99, 0.93, 0.79), smoothstep(0.72, 0.90, grain(g * 0.8)) * 0.22 * uPoster);
    c = mix(c, c * vec3(1.0, 0.86, 0.73), clamp(1.0 - (1.0 - uv.y) * 1.8, 0.0, 1.0) * 0.4 * uPoster);
  }
  oColor = vec4(min(c, 1.0), 1.0);
}`;
