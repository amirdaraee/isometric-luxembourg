// The map's art style (the owner, 24 Dec 2026, of six directions: numbers 4 and 3): a sunny comic while the sun is up,
// each thing in its own colour made vivid, with bold ink lines, warm sun and blue shade; the blue hour with lit
// windows and lamps once it is down, and one passing into the other through dusk. Spec: v2/docs/specs/art-style.md.
//
// It is made here, from the same layers as the plain light: the sun's place, the cast shadows, the seasons and the
// weather are the light pass's own. ?off=style shows the plain look, which the checks measure.
import { CAM_GLSL, LIGHT_CUT_FS, LIGHT_FS, OCT_GLSL, VIEW_GLSL, WIN_VS, WORLD_GLSL } from "./shaders.ts";

/** How much of the day's comic shows at a sun elevation (degrees): 1 by day, 0 at night. */
export function dayShare(el: number): number {
  const t = Math.max(0, Math.min(1, el / 9));
  return t * t * (3 - 2 * t);
}

/** The style's colours (sRGB; a light may pass 255). */
export const INKS = {
  ink: [22, 24, 48], sun: [270, 256, 232], shade: [158, 154, 184], slate: [96, 122, 152], glass: [70, 160, 214],
  pavement: [268, 250, 222], crown: [262, 285, 250],
  nightCool: [48, 62, 128], nightDusk: [128, 104, 168], nightInk: [12, 12, 34], nightWarm: [255, 190, 88],
  sunsetCool: [96, 84, 150], sunsetDusk: [226, 144, 146],
} as const;

const v3 = (c: readonly number[]) => `vec3(${c.map((v) => (v / 255).toFixed(4)).join(", ")})`;
function swap(src: string, from: string, to: string): string {
  if (!src.includes(from)) throw new Error("shader text not found: " + from);
  return src.replace(from, to);
}

const STYLE_GLSL = `
uniform float uDay;         // how much of the day shows (1 day, 0 night)
uniform float uPlain;         // 1: the fronts are drawn without their openings (the far view): the mask alone says where a window is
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
vec3 satur(vec3 c, float k) { return clamp(mix(vec3(lumOf(c)), c, k), 0.0, 1.0); }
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
    bool roof = (layer == 5 || (layer == 6 && k < 2)) && abs(n.z) > 0.2;      // a steep mansard is a roof too; an added thing (2: v2/three/extras) has its own colour
    float la = lumOf(alb.rgb);
    bool pane = layer == 5 && texelFetch(uNormal, fc, 0).a > 0.5;             // a wall of glass (three/glass.ts) has its own sky in it
    bool glass = pane || layer == 5 && win > 0.1 && (alb.b > alb.r + 0.05 || la < 0.32);
    // lying ground takes the light of a level: under a low sun its hollows would be blotches
    float ndl = layer >= 1 && layer <= 4 && n.z > 0.7 ? mix(dot(n, sv), sv.z, 0.85) : dot(n, sv);
    float castS = sh * (1.0 - 0.8 * uWeather.x);
    float sunlit = layer == 7 ? smoothstep(-0.15, 0.55, ndl) * (1.0 - 0.55 * castS) : (ndl > 0.06 ? 1.0 : 0.0) * (1.0 - castS);
    // the last flecks of a setting sun between the houses are specks, not light: the ground goes out as one
    if (layer >= 1 && layer <= 4) sunlit *= smoothstep(5.0, 10.0, uSun.w);
    vec3 day = vec3(0.0), night = vec3(0.0);
    float shut = closedIn(fc, P, n);
    if (uDay > 0.0) {
      bool rock = layer <= 4 && layer != 3 && n.z < 0.62;
      // a cliff is lit softly, so it is stone and not a sheet with holes
      float s = rock ? smoothstep(-0.25, 0.7, dot(n, sv)) * (1.0 - castS) : sunlit;
      vec3 b = mix(alb.rgb, F, 0.4);
      if (snowy) b = c;
      else if (crown) b = satur(c, 1.12) * ${v3(INKS.crown)};
      else if (rock) b = satur(c, 1.45) * ${v3(INKS.pavement)};
      else if (layer == 3) b = satur(c, 1.35);
      else if (green) b = satur(c, 1.3) * 1.04;
      else if (layer <= 4) b = satur(b, 1.5) * 1.04 * ${v3(INKS.pavement)};
      else {
        // a pale colour is made vivid; one that is strong already is kept, or it would glare
        float mx = max(b.r, max(b.g, b.b)), sat = (mx - min(b.r, min(b.g, b.b))) / max(mx, 0.01);
        b = layer >= 8 ? satur(c, 1.25) * 1.04 : satur(b, mix(1.5, 0.88, smoothstep(0.28, 0.62, sat))) * 1.04;
        // slate and metal roofs are blue; a tiled roof keeps its own red
        float chroma = max(alb.r, max(alb.g, alb.b)) - min(alb.r, min(alb.g, alb.b));
        if (roof) b = mix(b, mix(satur(b, 0.75), ${v3(INKS.slate)} * (0.6 + 1.5 * min(la, 0.36)), 0.35 + 0.4 * smoothstep(0.3, 0.6, la)), 1.0 - smoothstep(0.17, 0.23, chroma));
      }
      day = b * mix(${v3(INKS.shade)}, ${v3(INKS.sun)}, s) * (1.0 - 0.5 * shut);
      if (pane) day = b * mix(vec3(0.74, 0.80, 0.92), vec3(1.06), s) * (1.0 - 0.3 * shut);
      else if (glass) day = mix(day, ${v3(INKS.glass)} * (0.5 + 0.9 * la), 0.45);
      day = clamp(day, 0.0, 1.0);
      day = mix(day, day * day * (3.0 - 2.0 * day), 0.45);
      day = satur(pow(day, vec3(0.84)), 1.08);
      // a low sun paints everything warmer; rain and cloud take a little of the colour out
      day *= mix(vec3(1.0, 0.86, 0.76), vec3(1.0), smoothstep(2.0, 14.0, uSun.w));
      day = mix(day, vec3(lumOf(day)) * vec3(0.94, 1.0, 1.04), 0.28 * uWeather.x);
    }
    if (uDay < 1.0) {
      vec3 s = snowy ? c : clamp(mix(vec3(lumOf(alb.rgb)), crown || green ? c : mix(alb.rgb, F, 0.5), 1.25), 0.0, 1.0);
      if (pane) s = mix(s, vec3(lumOf(s)), 0.6) * 0.8;      // dark glass, not a blue lamp
      float rose = smoothstep(-7.0, 1.0, uSun.w);      // the sky just after the sun has gone
      vec2 sky = turnOut(vec2(0.5, -0.45));
      float face = 0.35 + 0.65 * clamp(dot(n, vec3(sky, 0.55)), 0.0, 1.0);
      night = s * mix(mix(${v3(INKS.nightCool)}, ${v3(INKS.sunsetCool)}, rose), mix(${v3(INKS.nightDusk)}, ${v3(INKS.sunsetDusk)}, rose), face) * (1.0 - 0.55 * shut);
      if ((glass || (uPlain > 0.5 && layer == 5)) && win > 0.7) night = mix(night, ${v3(INKS.nightWarm)} * (0.8 + 0.35 * la), 0.96);
      night = mix(night, night * night * (3.0 - 2.0 * night), 0.25) * 1.1;
      if ((layer == 6 || layer == 4) && k == 3) night = mix(night, (alb.b > alb.r + 0.1 && la > 0.45 ? ${v3(INKS.nightWarm)} : alb.rgb * 1.12), 0.9);     // (glass by the lamp behind it) a shop's window, a sign, a lamp of the extras
    }
    lit = mix(night, day, uDay);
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
 * are, WIN_VS) and a mark of its own. */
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
uniform float uDay;
uniform float uGlow;       // how much the night's lights glow
uniform vec4 uInkK;        // depth of a silhouette (m), least by the pixel's size (m), crease cosine, the lines' strength
uniform float uInkW;       // a line's width (device px, 1 to 3)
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
    float cut0 = max(uInkK.x, uInkK.y);
    bool leafy = lay == 7;
    float sil = leafy ? mix(0.6, 0.45, uDay) : mix(0.92, 0.96, uDay);
    int w = int(uInkW + 0.5);
    for (int i = 0; i < 4; i++) {
      ivec2 e = i == 0 ? ivec2(1, 0) : i == 1 ? ivec2(-1, 0) : i == 2 ? ivec2(0, 1) : ivec2(0, -1);
      ivec2 q = p + e;
      float dq = dAt(q);
      int lq = layAt(q);
      // ground before ground is a bank's edge only where it is a real drop: a slope seen flat would be scribbled over
      float cut = lay <= 4 && lq <= 4 ? 3.5 * cut0 : cut0;
      if (dq - d > cut || (w > 1 && dAt(p + 2 * e) - d > cut) || (w > 2 && !leafy && dAt(p + 3 * e) - d > cut)) line = max(line, sil);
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
  vec3 ink = mix(${v3(INKS.nightInk)}, ${v3(INKS.ink)}, uDay);
  if (uLimbInk > 0.0 && lay == 7 && (k < 1 || k > 4)) ink = c * uLimbInk;
  c = mix(c, ink, line * uInkK.w);
  if (uFog.x > 0.0 && d < 1e8) {
    float z = worldAt(gl_FragCoord.xy, texelFetch(uDepth, p, 0).r).z;
    float f = uFog.x * (0.25 + 0.65 * (1.0 - smoothstep(uFog.z, uFog.w, z)));
    c = mix(c, mix(vec3(0.20, 0.20, 0.34), vec3(0.93, 0.94, 0.95), uDay), clamp(f, 0.0, 0.85));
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

/** The soft focus (v2/docs/specs/three-viewer.md "Soft focus"): the widest spot's radius (CSS px), by day and by night how much more a bright spot weighs, and the scale
 * (screen px a map px) from which there is any and at which it is whole. */
export const FOCUS = { radius: 4.5, bright: [1, 7], from: 0.35, whole: 1.1 };
/** How strong the soft focus is at a scale: none from afar. */
export const focusAt = (scale: number): number => { const t = Math.min(1, Math.max(0, (scale - FOCUS.from) / (FOCUS.whole - FOCUS.from))); return t * t * (3 - 2 * t); };
/** How deep the middle of the picture lies (m along the look), from a grid of its pixels: what is looked at, and sharp. */
export const FOCUS_VS = `#version 300 es
precision highp float;
in vec2 aCorner;
uniform highp sampler2D uDepth;
uniform vec2 uDepthRange;
flat out float vFocus;
void main() {
  ivec2 n = textureSize(uDepth, 0);
  float d[25]; float s = 0.0, k = 0.0;
  for (int i = 0; i < 25; i++) {
    vec2 at = vec2(0.5) + (vec2(float(i % 5), float(i / 5)) - 2.0) * vec2(0.07, 0.05);
    float v = texelFetch(uDepth, ivec2(at * vec2(n)), 0).r;
    d[i] = v >= 1.0 ? -1.0 : v;
    if (v < 1.0) { s += v; k += 1.0; }
  }
  // twice: without what stands far before the rest (a plane that passes)
  float m = k > 0.0 ? s / k : 0.5, near = 30000.0 / (uDepthRange.y - uDepthRange.x);
  s = 0.0; k = 0.0;
  for (int i = 0; i < 25; i++) if (d[i] >= 0.0 && abs(d[i] - m) < near) { s += d[i]; k += 1.0; }
  vFocus = (uDepthRange.x + (k > 0.0 ? s / k : m) * (uDepthRange.y - uDepthRange.x)) / 100.0;
  gl_Position = vec4(aCorner * 2.0 - 1.0, 0.0, 1.0);
}`;
/** The soft focus (half the frame's size each way): each pixel a round spot of its neighbours, as wide as it lies out of focus; bright ones weigh more, so a lamp far off is a disc. */
export const FOCUS_FS = `#version 300 es
precision highp float;
uniform sampler2D uSrc;
uniform highp sampler2D uDepth;
uniform vec2 uDepthRange;
uniform vec2 uOut;         // the target's size (px)
uniform vec4 uFocus;       // the widest spot's radius (px of the source), the depth from the middle to the picture's top (m), how much more a bright spot weighs
flat in float vFocus;
out vec4 oColor;
float soft(vec2 uv) {
  float v = texture(uDepth, uv).r;
  if (v >= 1.0) return 0.0;
  float d = (uDepthRange.x + v * (uDepthRange.y - uDepthRange.x)) / 100.0 - vFocus;
  return d < -1200.0 ? 0.0 : smoothstep(0.38, 1.15, abs(d) / uFocus.y);      // (a plane is drawn far before all: sharp)
}
void main() {
  vec2 uv = gl_FragCoord.xy / uOut, px = 1.0 / vec2(textureSize(uSrc, 0));
  float own = soft(uv);
  vec4 c = texture(uSrc, uv);
  if (own <= 0.004) { oColor = vec4(c.rgb, 0.0); return; }
  float R = own * uFocus.x, w = 1.0;
  vec3 s = c.rgb;
  for (int i = 1; i < 24; i++) {
    float r = sqrt(float(i) / 23.0) * R, a = float(i) * 2.39996323;
    vec2 q = uv + vec2(cos(a), sin(a)) * r * px;
    vec3 v = texture(uSrc, q).rgb;
    float l = dot(v, vec3(0.299, 0.587, 0.114));
    // (what is sharp does not run out into what is soft)
    float k = (1.0 + uFocus.z * l * l * l) * smoothstep(-0.05, 0.6, soft(q) * uFocus.x / max(r, 0.5));
    s += v * k; w += k;
  }
  oColor = vec4(s / w, own);
}`;

/** To the canvas: the edges smoothed, the night's glow, and a soft top and foot (a miniature's lens). */
export const STYLE_POST_FS = `#version 300 es
precision highp float;
precision highp int;
uniform sampler2D uSrc;
uniform sampler2D uBlur;
${VIEW_GLSL}
uniform float uLens;       // the lens's strength (0: none)
uniform sampler2D uSoft;
uniform float uSoftOn;     // 1: the soft focus (FOCUS_FS) in its place
out vec4 oColor;
float lum(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }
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
  if (uSoftOn > 0.5) { vec4 f = texture(uSoft, uv); c = mix(c, f.rgb, smoothstep(0.06, 0.4, f.a)); }
  else c = mix(c, bl.rgb, uLens * smoothstep(0.26, 0.56, abs(uv.y - 0.47)));
  c += vec3(1.0, 0.62, 0.28) * bl.a * 0.32;
  oColor = vec4(min(c, 1.0), 1.0);
}`;
