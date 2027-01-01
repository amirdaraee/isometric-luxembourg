// GLSL of the three.js viewer's G-pass (v2/docs/specs/three-viewer.md): the map's own geometry into the same buffers
// the tiles fill in today's viewer (its colour and layer, its normal and class), and a third with what each pixel is.
// Nothing of the light is here: the light, the night, the weather and the style are gl/shaders.ts's and gl/style.ts's.
import { GLASS_GLSL } from "./glass.ts";
import { CAM_GLSL, OCT_GLSL, VIEW_GLSL, WORLD_GLSL } from "../gl/shaders.ts";

const OUT = `
layout(location = 0) out vec4 oAlbedo;    // colour, layer / 255
layout(location = 1) out vec4 oNormal;    // octahedral normal, class / 255
layout(location = 2) out vec4 oId;        // what it is: its number (two bytes), its class (v2/layers/common.py CLASS); a tree: its tuft, 18, its clump
vec4 idOf(float n, float cls, float more) { return vec4(mod(n, 256.0), floor(mod(n, 65536.0) / 256.0), cls, more) / 255.0; }
`;

/** v2/layers/detail.py ihash and vnoise, to the bit: a 64-bit hash in two words. */
const HASH = `
uvec2 mul64(uvec2 a, uint c) {
  uint a0 = a.x & 0xFFFFu, a1 = a.x >> 16, c0 = c & 0xFFFFu, c1 = c >> 16;
  uint p00 = a0 * c0, p01 = a0 * c1, p10 = a1 * c0, p11 = a1 * c1;
  uint mid = (p00 >> 16) + (p01 & 0xFFFFu) + (p10 & 0xFFFFu);
  return uvec2(a.x * c, p11 + (p01 >> 16) + (p10 >> 16) + (mid >> 16) + a.y * c);
}
uvec2 mixIn(uvec2 h, float x, uint c) {
  int i = int(x);
  h ^= mul64(uvec2(uint(i), i < 0 ? 0xFFFFFFFFu : 0u), c);
  h ^= uvec2((h.x >> 15) | (h.y << 17), h.y >> 15);
  return mul64(h, 0x2C1B3C6Du);
}
float hashOut(uvec2 h) { return float((h.x ^ ((h.x >> 13) | (h.y << 19))) & 0xFFFFu) / 65535.0; }
float ihash(float a, float b) { return hashOut(mixIn(mixIn(uvec2(0u), a, 0x9E3779B1u), b, 0x85EBCA77u)); }
float ihash(float a, float b, float c) { return hashOut(mixIn(mixIn(mixIn(uvec2(0u), a, 0x9E3779B1u), b, 0x85EBCA77u), c, 0xC2B2AE3Du)); }
float vnoise(float x, float y, float scale, float seed) {
  vec2 q = vec2(x, y) / scale, i = floor(q), f = q - i;
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(ihash(i.x, i.y, seed), ihash(i.x + 1.0, i.y, seed), f.x),
             mix(ihash(i.x, i.y + 1.0, seed), ihash(i.x + 1.0, i.y + 1.0, seed), f.x), f.y);
}
// how much of a pixel (px metres) a line \`w\` wide every \`period\` covers (detail.py soft_band)
float cover(float x, float period, float w, float px) {
  float r = mod(x + 0.5 * period, period) - 0.5 * period;
  px = clamp(px, 1e-3, period);
  return clamp((min(r + 0.5 * px, 0.5 * w) - max(r - 0.5 * px, -0.5 * w)) / px, 0.0, 1.0);
}
`;

/** v2/layers/cliffs.py: a rock face, dry stone and coursed masonry, from a point's own place. uTones: the palette's
 * rock 1 to 3, cleft, dry stone 1 to 3, joint, masonry 1 to 3, joint, a casemate's opening. */
const STONE = `
uniform vec3 uTones[13];
vec3 rock(float a0, float z) {
  float v = 0.6 * vnoise(a0, z * 14.0 / 8.0, 14.0, 301.0) + 0.4 * ihash(floor((z + 0.8 * (vnoise(a0, z, 9.0, 302.0) - 0.5)) / 3.2), 303.0);
  vec3 c = uTones[int(clamp(floor(v * 3.0), 0.0, 2.0))];
  float a = a0 + 2.4 * (vnoise(z, 0.0, 8.0, 304.0) - 0.5);
  float k = floor(a / 11.0);
  if (a < (k + 0.15 + 0.7 * ihash(k, 305.0)) * 11.0) k -= 1.0;
  bool cleft = false;
  for (int i = 0; i < 2; i++) {
    float kk = k + float(i), d = (a - (kk + 0.15 + 0.7 * ihash(kk, 305.0)) * 11.0) * (i == 0 ? 1.0 : -1.0);
    float open = clamp((vnoise(z, kk * 3.1 * 7.0, 7.0, 306.0) - 0.3) / 0.3, 0.0, 1.0);
    if (i == 0 && d < 2.6 * (0.5 + ihash(kk, 308.0)) && open > 0.15) c *= 0.86;
    if (d < 0.5 * (0.5 + ihash(kk, 307.0)) * open) cleft = true;
  }
  float zz = z + 0.3 * (vnoise(a0, z, 6.0, 309.0) - 0.5), r = floor(zz), x = (a0 + 1.3 * ihash(r, 310.0)) / 2.6, q = floor(x), u = x - q;
  float s0 = 0.1 + 0.4 * ihash(r, q, 311.0);
  if (ihash(r, q, 313.0) < 0.5 && u > s0 && u < s0 + 0.25 + 0.5 * ihash(r, q, 312.0)) {
    float px = clamp(uPx, 0.01, 1.0);                           // a stroke thinner than a pixel is as faint as its share of it
    c *= 1.0 - 0.26 * clamp((min(zz - r + 0.5 * px, 0.15) - max(zz - r - 0.5 * px, 0.0)) / px, 0.0, 1.0);
  }
  if (vnoise(a0, z * 1.1 / 13.0, 1.1, 314.0) > 0.8) c *= 0.91;
  return cleft ? uTones[3] : c;
}
// courses of stones: along the face from a whole number of stones (cell), z; K: course, stone, joint; the patches' p
vec3 courses(float along, float cell, float z, vec3 K, vec4 p, int tones, float seed) {
  float r = floor(z / K.x), aa = along / K.y + 0.5 * mod(r, 2.0) + 0.25 * (ihash(r, seed) - 0.5), q = floor(aa);
  vec3 c = uTones[tones + int(min(ihash(q + cell, r, seed + 1.0) * 3.0, 2.0))];
  c *= p.x + p.y * vnoise(along + cell * K.y, z * p.z / p.w, p.z, seed + 2.0);
  float wide = max(K.z, uPx * 1.2);                             // a joint is a pixel wide at least, and as faint as it is thin
  if ((aa - q) * K.y < wide || (z / K.x - r) * K.x < wide) c = mix(c, uTones[tones + 3], min(1.0, 1.3 * K.z / wide));
  return min(c, 1.0);
}
vec3 dryStone(float a, float z) { return courses(a, 0.0, z, vec3(0.45, 0.8, 0.05), vec4(0.9, 0.18, 5.0, 3.0), 4, 31.0); }
vec3 masonry(float a, float cell, float z) { return courses(a, cell, z, vec3(0.5, 1.0, 0.05), vec4(0.87, 0.2, 7.0, 4.0), 8, 41.0); }
`;

const FRAG = `precision highp float;
precision highp int;
uniform int uOff;          // the layers switched off (a bit each)
uniform vec3 uFwd;         // the way the camera looks
uniform float uPx;         // metres a screen pixel
${OCT_GLSL}${OUT}
void gone(int layer) { if (((uOff >> layer) & 1) == 1) discard; }
`;

// ------------------------------------------------------------------------------------------------ the ground
/** A square of the plan (v2/three/plan.py) laid on the terrain: the grid's corners at the height grid's heights. */
export const GROUND_VS = `precision highp float;
precision highp int;
in vec2 position;                 // 0 to 1 across the tile and away from the first camera
uniform mat4 modelViewMatrix;
uniform mat4 projectionMatrix;
uniform highp sampler2D uZ;
uniform vec3 uGrid;               // the tile's middle on the height grid (cells), and cells a metre
uniform float uSide;
out vec2 vUV;
out vec2 vCell;
out vec3 vAt;                     // from the tile's middle: E, N; z
float zAt(vec2 g) {
  ivec2 hi = textureSize(uZ, 0) - 1, i = ivec2(floor(g));
  vec2 f = g - vec2(i);
  ivec2 a = clamp(i, ivec2(0), hi), b = clamp(i + 1, ivec2(0), hi);
  return mix(mix(texelFetch(uZ, a, 0).r, texelFetch(uZ, ivec2(b.x, a.y), 0).r, f.x),
             mix(texelFetch(uZ, ivec2(a.x, b.y), 0).r, texelFetch(uZ, b, 0).r, f.x), f.y);
}
void main() {
  vec2 q = (position - 0.5) * uSide;
  vec2 en = vec2(q.x - q.y, q.x + q.y) * 0.7071067811865476;
  vCell = uGrid.xy + en * uGrid.z;
  vUV = position;
  vAt = vec3(en, zAt(vCell - 0.5));
  gl_Position = projectionMatrix * (modelViewMatrix * vec4(vAt, 1.0));
}`;

/** One picture of the plan (uSplit 0), or its layers put together here while one of them is switched off. */
export const GROUND_FS = `${FRAG}${HASH}${STONE}
in vec2 vUV;
in vec2 vCell;
in vec3 vAt;
uniform sampler2D uC;             // the plan's picture
uniform sampler2D uD;             // layer x 32 + class; number (two bytes), class
uniform sampler2D uR;             // the relief's shade
uniform sampler2D uW;             // the water that ways hide
uniform sampler2D uG;             // the ground that ways and water hide in it
uniform sampler2D uK;
uniform int uSplit;
uniform vec4 uSub;                // the part of a coarser tile's picture while the tile's own loads
uniform sampler2D uSlope;         // the terrain's gradient
uniform vec2 uCells;              // the height grid's size
uniform vec2 uAbs;                // the tile's middle, LUREF
uniform int uHoles;               // the casemates' gun branches: where each ends (from uHoleAt, LUREF) and its way out; its floor (cliffs.py openings)
uniform vec4 uHole[32];
uniform float uHoleZ[32];
uniform vec2 uHoleAt;
uniform float uHoleSize[6];       // half its width, sill, side, arch, from, to (cliffs.py OPENING)
bool opening(vec3 p) {
  vec2 e = uAbs - uHoleAt + p.xy;
  for (int i = 0; i < uHoles; i++) {
    vec2 d = e - uHole[i].xy, u = uHole[i].zw;
    float along = dot(d, u), across = abs(d.x * u.y - d.y * u.x), h = p.z - uHoleZ[i] - uHoleSize[1];
    if (across < uHoleSize[0] && along > uHoleSize[4] && along < uHoleSize[5] && h > 0.0
      && h < uHoleSize[2] + uHoleSize[3] * sqrt(max(0.0, 1.0 - across * across / (uHoleSize[0] * uHoleSize[0])))) return true;
  }
  return false;
}
uniform vec3 uPaper;
uniform vec3 uInk;
int classAt(ivec2 p) {
  p = clamp(p, ivec2(0), ivec2(511));
  if (uSplit == 1) return int(texelFetch(uK, p, 0).r * 255.0 + 0.5);
  int v = int(texelFetch(uD, p, 0).r * 255.0 + 0.5);
  return v / 32 == 1 ? v % 32 : 0;
}
bool face(int k) { return k >= 14 && k != 16; }
uniform vec3 uConcrete[4];        // where no steep ground is natural rock: a place, LUREF, and how far round it (0: none)
/** A retaining wall: slabs of concrete, their joints, and the rain's streaks. */
vec3 concrete(float a, float z) {
  float j = max(cover(a, 3.0, 0.07, max(uPx, 0.0625)), cover(z, 2.4, 0.07, max(uPx, 0.0625)));
  return vec3(0.72, 0.73, 0.74) * (1.0 - 0.22 * j) * (1.0 + (ihash(floor(a / 3.0), floor(z / 2.4)) - 0.5) * 0.07) * (1.0 - 0.07 * ihash(floor(a / 0.35), 3.0));
}
void main() {
  vec2 uv = uSub.xy + vUV * uSub.zw;
  ivec2 p = clamp(ivec2(uv * 512.0), ivec2(0), ivec2(511));
  vec4 d = floor(texelFetch(uD, p, 0) * 255.0 + 0.5);
  if (d.r < 0.5) discard;
  int layer = int(d.r) / 32, k = int(d.r) % 32;
  vec3 c;
  if (uSplit == 0) c = texture(uC, uv).rgb;
  else {
    bool g = ((uOff >> 1) & 1) == 0, r = ((uOff >> 2) & 1) == 0;
    vec3 seen = texture(uC, uv).rgb, shade = texture(uR, uv).rgb;
    vec4 w = texture(uW, uv), under = texture(uG, uv);
    int top = layer;                       // (what is hidden has its colours past its edge: nothing to divide by)
    c = (!g ? uPaper : under.a > 0.5 ? under.rgb : min(seen / max(shade, vec3(0.05)), vec3(1.0))) * (r ? shade : vec3(1.0));
    layer = g ? 1 : r ? 2 : 0;
    k = g ? int(texelFetch(uK, p, 0).r * 255.0 + 0.5) : 0;
    if (((uOff >> 3) & 1) == 0 && (top == 3 || w.a > 0.5)) { c = top == 3 ? seen : w.rgb; layer = 3; k = 1; }
    if (((uOff >> 4) & 1) == 0 && top == 4) { c = seen; layer = 4; k = 1; }
    if (layer == 0) discard;
    if (layer < 3) d.gba = vec3(0.0, 0.0, 1.0); else if (layer == 3) d.gba = vec3(0.0, 0.0, 3.0);
  }
  // a face's border runs between the plan's texels, each of which is metres of the face
  float edge = 1.0, near0 = 1.0 - smoothstep(0.25, 0.8, uPx);
  vec2 slope = texture(uSlope, vCell / uCells).rg;
  if (layer == 1 && near0 > 0.0 && dot(slope, slope) > 0.09) {
    vec2 g = uv * 512.0 - 0.5, f = fract(g), f2 = f * f, f3 = f2 * f;
    ivec2 q = ivec2(floor(g));
    vec2 w[4] = vec2[4]((1.0 - f) * (1.0 - f) * (1.0 - f) / 6.0, (4.0 - 6.0 * f2 + 3.0 * f3) / 6.0,       // a cubic B-spline: a smooth line
                        (1.0 + 3.0 * f + 3.0 * f2 - 3.0 * f3) / 6.0, f3 / 6.0);
    int kk[16];
    float of = 0.0, best = -1.0;
    for (int i = 0; i < 16; i++) { kk[i] = classAt(q + ivec2(i & 3, i >> 2) - 1); if (face(kk[i])) of += w[i & 3].x * w[i >> 2].y; }
    if (of > 0.0 && of < 1.0) {
      bool stone = of >= 0.5;
      ivec2 at = p;
      for (int i = 0; i < 16; i++) {
        float u = w[i & 3].x * w[i >> 2].y;
        if (kk[i] > 0 && face(kk[i]) == stone && u > best) { best = u; k = kk[i]; at = q + ivec2(i & 3, i >> 2) - 1; }
      }
      if (!stone && uSplit == 0) c = texelFetch(uC, clamp(at, ivec2(0), ivec2(511)), 0).rgb;
      edge = clamp(abs(of - 0.5) / max(fwidth(of), 1e-4), 0.0, 1.0);
    }
  }
  if (layer == 1 && face(k)) {                                  // a face: its stone by its place, not the plan's smear of it
    float a = (uAbs.x + uAbs.y + vAt.x + vAt.y) * 0.7071067811865476;
    float near = near0;
    bool walled = false;
    for (int i = 0; i < 4; i++) walled = walled || distance(uAbs + vAt.xy, uConcrete[i].xy) < uConcrete[i].z;
    if (walled && k == 14) c = concrete(a, vAt.z);
    else if (near > 0.0) c = mix(c, k == 14 ? (opening(vAt) ? uTones[12] : rock(a, vAt.z)) : k == 15 ? dryStone(a, vAt.z) : masonry(a, 0.0, vAt.z), near);
    if (k > 16) k -= 3;                                         // (plan.py TOWN_K: a built face, rock or dry stone to the light)
  }
  c = mix(c, uInk, 0.4 * near0 * (1.0 - edge));
  vec3 n = vec3(0.0, 0.0, 1.0);
  if (layer != 3) {
    n = normalize(vec3(-slope, 1.0));
    float t = -dot(n, uFwd);                                    // a seen surface faces the camera (render.py terrain)
    if (t < 0.02) n = normalize(n - (0.02 - t) * uFwd);
  }
  oAlbedo = vec4(c, float(layer) / 255.0);
  oNormal = vec4(octEncode(n), float(k) / 255.0, 0.0);
  oId = vec4(d.gba / 255.0, 0.0);
}`;

// ------------------------------------------------------------------------------------------------ what stands
/** A block's triangles (v2/three/bake.py VERTEX). */
export const BLOCK_VS = `precision highp float;
precision highp int;
in vec3 position;                 // from the block's corner
in vec4 aNrm;                     // its normal; how far (a quarter of m) towards the camera it is drawn
in vec4 aCol;                     // its colour, or its sheet's mean; what it is made of (bake.py MAT)
in vec2 aUV;                      // its place on its sheet (texels), or along its face and up it (m)
in vec4 aMeta;                    // layer, k, class, flags
in vec2 aExt;                     // number; the stones along the face before aUV's 0
uniform mat4 modelViewMatrix;
uniform mat4 projectionMatrix;
uniform float uZPerM;
flat out vec3 vN;
flat out vec4 vCol;
flat out vec4 vMeta;
flat out vec2 vExt;
out vec2 vUV;
out vec3 vP;
in float aCell;                   // which of a far block's squares it is of (0 in any other block)
uniform uvec2 uWait;              // of a block seen from afar: the squares it stands in for now (three/standin.ts)
bool stands(float c) { uint i = uint(c + 0.5); return (((i < 32u ? uWait.x : uWait.y) >> (i & 31u)) & 1u) == 1u; }
uniform highp sampler2D uCrops;   // what grows on the fields today (crops.ts table)
void main() {
  vec3 at = position;
  if (int(aCol.a * 255.0 + 0.5) == 7) at.z += aUV.y * texelFetch(uCrops, ivec2(int(aCol.r * 255.0 + 0.5) * 8 + int(aCol.b * 255.0 + 0.5) / 32, 0), 0).a;
  gl_Position = projectionMatrix * (modelViewMatrix * vec4(at, 1.0));
  gl_Position.z -= aNrm.w * 4.0 * 2.0 * uZPerM;
  vN = aNrm.xyz; vCol = aCol; vMeta = aMeta; vExt = aExt; vUV = aUV; vP = at;
  if (!stands(aCell)) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
}`;

export const BLOCK_FS = `${FRAG}${HASH}${STONE}${GLASS_GLSL}
flat in vec3 vN;
flat in vec4 vCol;
flat in vec4 vMeta;
flat in vec2 vExt;
in vec2 vUV;
in vec3 vP;
uniform sampler2D uSheet;
uniform vec3 uSheetSize;          // the sheet's whole size (texels); texels of uSheet to one of it (0: not loaded)
uniform vec2 uAbs;                // the block's corner, LUREF
uniform int uCutN;                // the buildings a cutaway replaces now
uniform float uCutIdx[16];
uniform highp sampler2D uCrops;   // what grows on the fields today (crops.ts table)
float soft(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(ihash(i.x, i.y), ihash(i.x + 1.0, i.y), f.x), mix(ihash(i.x, i.y + 1.0), ihash(i.x + 1.0, i.y + 1.0), f.x), f.y); }
/** A field: its crop's colour in rows along it, a tractor's lanes, and darker and paler places. who: the crop, the way of its rows, pace and number. */
vec3 field(vec3 who, vec2 p, float side) {
  int own = int(who.b * 255.0 + 0.5), x = int(who.r * 255.0 + 0.5) * 8 + own / 32;
  vec4 top = texelFetch(uCrops, ivec2(x, 0), 0), gap = texelFetch(uCrops, ivec2(x, 1), 0);
  float rows = texelFetch(uCrops, ivec2(x, 2), 0).r, a = who.g * 3.14159265, across = dot(p, vec2(-sin(a), cos(a))), n = float(own % 32);
  if (top.a < 0.03 && side > 0.5) discard;
  across += (soft(p / 23.0) - 0.5) * 0.7;                                     // no row is ruled with a ruler
  float seen = 1.0 - smoothstep(0.22, 0.6, uPx / gap.a), w = abs(fract(across / gap.a) - 0.5) * 2.0;
  vec3 c = mix(top.rgb, gap.rgb, rows * mix(0.42, smoothstep(0.45, 0.8, w), seen));
  if (gap.a < 1.5) {                                                          // the lanes that are driven again and again
    float l = abs(mod(across + n, 24.0) - 12.0), lane = smoothstep(0.35 + uPx * 0.7, 0.2, abs(l - 1.1));
    c = mix(c, gap.rgb * 0.86, 0.55 * lane * (1.0 - smoothstep(0.5, 1.4, uPx)));
  }
  c *= 1.0 + (soft(p / 17.0 + n) - 0.5) * 0.16 + (soft(p / 61.0 + n) - 0.5) * 0.14 + (n / 31.0 - 0.5) * 0.1;
  c *= 1.0 + (ihash(floor(p.x / 0.4), floor(p.y / 0.4)) - 0.5) * 0.12 * (1.0 - smoothstep(0.2, 0.6, uPx));
  c = mix(vec3(dot(c, vec3(0.3, 0.55, 0.15))), c, 0.6) * 0.93;                // (the style makes ground vivid: gl/style.ts)
  return side > 0.5 ? c * 0.8 : c;
}
uniform vec2 uOpen;               // 1: shops and terraces have their people; the terraces stand
void main() {
  int layer = int(vMeta.x + 0.5), flags = int(vMeta.w + 0.5), mat = int(vCol.a * 255.0 + 0.5);
  gone(layer);
  if ((flags & 4) == 4 && uOpen.x < 0.5) discard;         // guests: gone when places are shut (v2/three/extras)
  if ((flags & 8) == 8 && uOpen.y < 0.5) discard;         // tables outside: from April to October
  vec3 n = normalize(vN);
  if (dot(n, uFwd) > 0.0) { if ((flags & 1) == 1) discard; n = -n; }
  if ((flags & 2) == 2) for (int i = 0; i < 16; i++) if (i < uCutN && vExt.x == uCutIdx[i]) discard;
  vec3 c = vCol.rgb;
  if (mat == 1) {
    vec2 dx = dFdx(vUV), dy = dFdy(vUV);
    if (uSheetSize.z > 0.0) {
      // the finer of a pixel's two ways decides, and two halvings at most (the charts are padded for no more)
      float lod = clamp(0.25 * log2(max(dot(dx, dx) * dot(dy, dy), 1e-12)) + log2(uSheetSize.z), 0.0, 2.0);
      vec4 s = textureLod(uSheet, vUV / uSheetSize.xy, lod);
      if (layer == 4 && s.a < 0.5) discard;
      if (s.a > 0.05) c = s.rgb / s.a;
    }
  } else if (mat == 2) {
    float row = floor(vUV.y / 0.5), px = max(length(fwidth(vUV)), 0.0625);
    float j = max(cover(vUV.y, 0.5, 0.06, px), cover(vUV.x + mod(row, 2.0) * 0.45, 0.9, 0.06, px));
    c *= 1.0 - 0.14 * j;
  } else if (mat == 3) c *= 1.0 - 0.28 * cover(vUV.x, 0.25, 0.06, max(fwidth(vUV.x), 0.0625));
  else if (mat == 4) {
    vec2 q = floor((uAbs + vP.xy) / 0.35);
    c *= 1.0 + (ihash(q.x, q.y) - 0.5) * 0.22 * (1.0 - smoothstep(0.2, 0.5, uPx));
  } else if (mat == 5 || mat == 6) {
    float near = 1.0 - smoothstep(0.25, 0.8, uPx);
    vec3 far = mat == 5 ? uTones[9] : uTones[1];
    c = near <= 0.0 ? far : mix(far, mat == 5 ? masonry(vUV.x, vExt.y, vUV.y)
      : rock((uAbs.x + uAbs.y + vP.x + vP.y) * 0.7071067811865476, vP.z), near);
  }
  else if (mat == 7) c = field(vCol.rgb, uAbs + vP.xy, n.z < 0.5 ? 1.0 : 0.0);
  float pane = layer == 5 && curtain((uAbs - uGlassAt) + vP.xy, vP.z, n, vExt.x, c) ? 1.0 : 0.0;
  oAlbedo = vec4(c, vMeta.x / 255.0);
  oNormal = vec4(octEncode(n), vMeta.y / 255.0, pane);          // 1: a wall of glass (gl/style.ts)
  oId = idOf(vExt.x, vMeta.z, 0.0);
}`;

// ------------------------------------------------------------------------------------------------ the trees
/** A leaf tuft: a ball stretched up or down (v2/layers/raster.py raster_ellipsoids), met by each pixel's own ray. */
export const TUFT_VS = `precision highp float;
precision highp int;
in vec2 position;                 // -1 to 1
in vec3 iC;
in vec2 iRB;                      // its radius, its half height
in vec4 iLight;                   // its tone; its kind (0 a whole crown, 1 the dark inside, 2 a tuft)
in vec4 iDark;                    // the crown's dark; its tree's class
in vec2 iId;
uniform mat4 modelViewMatrix;
uniform mat4 projectionMatrix;
uniform vec3 uRight;
uniform vec3 uUp;
uniform vec3 uFwd;
uniform float uGrow;              // a tuft that stands for others beside it is larger
out vec2 vXY;
flat out vec3 vC;
flat out vec2 vRB;
flat out vec4 vLight;
flat out vec4 vDark;
flat out vec2 vId;
in float iCell;
uniform uvec2 uWait;              // of a block seen from afar: the squares it stands in for now (three/standin.ts)
bool stands(float c) { uint i = uint(c + 0.5); return (((i < 32u ? uWait.x : uWait.y) >> (i & 31u)) & 1u) == 1u; }
void main() {
  vRB = iRB * (iLight.a * 255.0 > 1.5 ? uGrow : 1.0);
  vXY = position * vec2(vRB.x, length(vec2(vRB.x * uFwd.z, vRB.y * uUp.z)));
  vC = iC; vLight = iLight; vDark = iDark; vId = iId;
  gl_Position = projectionMatrix * (modelViewMatrix * vec4(iC + uRight * vXY.x + uUp * vXY.y, 1.0));
  if (!stands(iCell)) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
}`;

export const TUFT_FS = `${FRAG}
in vec2 vXY;
flat in vec3 vC;
flat in vec2 vRB;
flat in vec4 vLight;
flat in vec4 vDark;
flat in vec2 vId;
uniform vec3 uRight;
uniform vec3 uUp;
uniform float uZPerM;
float h3(vec3 p) { p = fract(p * vec3(0.1031, 0.1030, 0.0973)); p += dot(p, p.yxz + 33.33); return fract((p.x + p.y) * p.z); }
float ease(float x) { x = clamp(x, 0.0, 1.0); return x * x * (3.0 - 2.0 * x); }
void main() {
  gone(7);
  vec3 s = vec3(vRB.x, vRB.x, vRB.y), o = uRight * vXY.x + uUp * vXY.y, q = o / s, f = uFwd / s;
  float a = dot(f, f), b = dot(q, f), c = dot(q, q) - 1.0, disc = b * b - a * c;
  if (disc < 0.0) discard;
  float t = (-b - sqrt(disc)) / a;
  vec3 at = o + uFwd * t, n = normalize(at / (s * s)), P = vC + at;
  gl_FragDepth = gl_FragCoord.z + t * uZPerM;
  // the crown's colour (v2/layers/art_a.py crown_rgb, from where it depends on the point)
  int kind = int(vLight.a * 255.0 + 0.5);
  vec3 dark = vDark.rgb, col = vLight.rgb * (1.0 + (h3(floor(P / 0.3) + vId.x) - 0.5) * 0.08);
  if (kind == 1) col = col * 0.1 + dark * 0.9;
  else {
    float tall = max(vRB.y / vRB.x, 1.0), nz = n.z * tall / sqrt(max(1.0 - n.z * n.z + n.z * n.z * tall * tall, 1e-9));
    float up = nz + (h3(floor(P / 0.45) + vId.x + 5.0) - 0.5) * 0.5 * (1.0 - smoothstep(0.25, 0.6, uPx)), u;
    if (kind == 0) u = ease((0.38 - up) / 0.4) * 0.45;
    else {
      float mid = ease((0.25 - up) / 0.07) * 0.35;
      u = ease((-0.05 - up) / 0.07) * 0.92;
      col = col * (1.0 - mid) + dark * mid * 0.4;
    }
    col = col * (1.0 - u) + dark * u * 0.5;
  }
  oAlbedo = vec4(col, 7.0 / 255.0);
  oNormal = vec4(octEncode(n), vDark.a, (1.0 + mod(vId.x * 97.0, 251.0)) / 255.0);      // the tree's own number, for the wind
  oId = idOf(vId.x, 18.0, vId.y);
}`;

// ------------------------------------------------------------------------------------------------ the drawn lines
/** The lines the tiles have drawn into their colours (v2/layers/render.py _mesh_layer, trees), made here from the
 * geometry: where one face, thing or tuft ends on another. Copies the G-buffer with them. */
export const INK_FS = `#version 300 es
precision highp float;
precision highp int;
uniform sampler2D uAlbedo;
uniform sampler2D uNormal;
uniform sampler2D uId;
uniform highp sampler2D uDepth;
uniform vec3 uInk;                // the soft ink
uniform vec2 uInkK;               // its strength; a line's width (px, may be under one)
${CAM_GLSL}${VIEW_GLSL}${WORLD_GLSL}${OCT_GLSL}
layout(location = 0) out vec4 oAlbedo;
layout(location = 1) out vec4 oNormal;
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy);
  vec4 al = texelFetch(uAlbedo, p, 0);
  oNormal = texelFetch(uNormal, p, 0);
  float z = texelFetch(uDepth, p, 0).r;
  gl_FragDepth = z;
  int layer = int(al.a * 255.0 + 0.5);
  bool built = layer == 5 || layer == 6, tree = layer == 7 && int(oNormal.b * 255.0 + 0.5) < 5;
  if ((built || tree) && z < 1.0) {
    vec4 id = texelFetch(uId, p, 0);
    vec3 n = octDecode(oNormal.rg), P = worldAt(gl_FragCoord.xy, z);
    float m = (uDepthRange.y - uDepthRange.x) / 100.0, w = 0.0;
    int wide = int(clamp(floor(uInkK.y + 0.5), 1.0, 8.0));
    for (int i = 0; i < 4; i++) for (int j = 1; j <= wide; j++) {
      ivec2 e = (i == 0 ? ivec2(1, 0) : i == 1 ? ivec2(-1, 0) : i == 2 ? ivec2(0, 1) : ivec2(0, -1)) * j, q = p + e;
      if (any(lessThan(q, ivec2(0))) || any(greaterThanEqual(q, ivec2(uSize)))) break;
      float zq = texelFetch(uDepth, q, 0).r, dz = (zq - z) * m;
      int lq = int(texelFetch(uAlbedo, q, 0).a * 255.0 + 0.5);
      vec4 iq = texelFetch(uId, q, 0), nq = texelFetch(uNormal, q, 0);
      if (tree) {
        if (lq != 7 || int(nq.b * 255.0 + 0.5) >= 5) w = max(w, 0.9);
        else if (dz > 0.0 && iq.a != id.a) w = max(w, 0.75);
        else if (dz > 0.0 && iq.rg != id.rg) w = max(w, 0.15);
        continue;
      }
      if (lq == 5 || lq == 6) {
        vec3 no = octDecode(nq.rg);
        if (iq.rgb == id.rgb && dot(n, no) > 0.94
            && (abs(dz) < 1.0 || abs(dot(n, worldAt(vec2(q) + 0.5, zq) - P)) < 0.1)) continue;
        if (dz >= 0.0) w = 1.0;
      } else if (dz > -0.6) w = 1.0;
    }
    w *= min(uInkK.y, 1.0);
    if (tree) al.rgb = mix(al.rgb, vec3(28.0, 44.0, 24.0) / 255.0 * 0.55, w);
    else al.rgb = mix(al.rgb, uInk, w * uInkK.x);
  }
  oAlbedo = al;
}`;

/** What each second pixel is and how far, for the pointer, the labels and the sound (read back once the view rests). */
export const PICK_FS = `#version 300 es
precision highp float;
precision highp int;
uniform sampler2D uId;
uniform highp sampler2D uDepth;
layout(location = 0) out vec4 oId;
layout(location = 1) out vec4 oDepth;
void main() {
  ivec2 p = min(ivec2(gl_FragCoord.xy) * 2, textureSize(uDepth, 0) - 1);
  oId = texelFetch(uId, p, 0);
  float v = floor(texelFetch(uDepth, p, 0).r * 16777215.0 + 0.5);
  oDepth = vec4(mod(v, 256.0), mod(floor(v / 256.0), 256.0), floor(v / 65536.0), 255.0) / 255.0;
}`;
