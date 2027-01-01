// GLSL for the compositor (v2/docs/specs/compositor.md). The light pass is the viewer half of layer 9: the same
// march as v2/layers/light.py shadow_ref, step for step, so the checks measure what is seen.

export const CAM_GLSL = `
const float S30 = 0.5;
const float C30 = 0.8660254037844386;
const float R2 = 0.7071067811865476;
uniform vec2 uFrame;      // sx0, sy1 (screen metres)
uniform float uMpp;
uniform vec2 uDepthRange; // D0, D1 (cm)
uniform vec2 uHead;       // the camera's heading (heading.ts): cos, sin of its quarter turns; unset (0, 0): heading 0
vec2 headC() { return uHead == vec2(0.0) ? vec2(1.0, 0.0) : uHead; }
// a plan vector as heading 0 sees it, and back (exact: the cosine and sine are 0 or 1)
vec2 turnIn(vec2 p) { vec2 h = headC(); return vec2(h.x * p.x + h.y * p.y, -h.y * p.x + h.x * p.y); }
vec2 turnOut(vec2 p) { vec2 h = headC(); return vec2(h.x * p.x - h.y * p.y, h.y * p.x + h.x * p.y); }
// local world (E, N relative to the camera origin, z) -> (map px x, map px y, depth m)
vec3 projectLocal(vec3 w) {
  vec2 p = turnIn(w.xy);
  float u = (p.x + p.y) * R2;
  float f = (p.y - p.x) * R2;
  float sy = f * S30 + w.z * C30;
  return vec3((u - uFrame.x) / uMpp, (uFrame.y - sy) / uMpp, f * C30 - w.z * S30);
}
float depth01(float dm) { return (dm * 100.0 - uDepthRange.x) / (uDepthRange.y - uDepthRange.x); }
`;

/** The point a frame's pixel shows, from its depth (needs CAM_GLSL and VIEW_GLSL). */
export const WORLD_GLSL = `
// The point a frame's pixel shows, from its depth (0 to 1): local E, N (relative to the camera origin), z.
vec3 worldAt(vec2 frag, float d01) {
  float dm = (uDepthRange.x + d01 * (uDepthRange.y - uDepthRange.x)) / 100.0;
  vec2 m = fragToMap(frag);
  float u = uFrame.x + m.x * uMpp;
  float sy = uFrame.y - m.y * uMpp;
  float f = sy * S30 + dm * C30;
  float z = sy * C30 - dm * S30;
  return vec3(turnOut(vec2((u - f) * R2, (u + f) * R2)), z);
}
`;

export const VIEW_GLSL = `
uniform vec4 uView;       // centre x, centre y (map px), scale (device px per map px), unused
uniform vec2 uSize;       // canvas size (device px)
vec2 mapToClip(vec2 m) {
  vec2 s = (m - uView.xy) * uView.z + uSize * 0.5;
  return vec2(s.x / uSize.x * 2.0 - 1.0, 1.0 - s.y / uSize.y * 2.0);
}
vec2 fragToMap(vec2 frag) {
  return uView.xy + (vec2(frag.x, uSize.y - frag.y) - uSize * 0.5) / uView.z;
}
`;

export const OCT_GLSL = `
vec3 octDecode(vec2 o) {
  o = o * 2.0 - 1.0;
  vec3 v = vec3(o, 1.0 - abs(o.x) - abs(o.y));
  float t = max(-v.z, 0.0);
  v.x += v.x >= 0.0 ? -t : t;
  v.y += v.y >= 0.0 ? -t : t;
  return normalize(v);
}
vec2 octEncode(vec3 n) {
  n /= (abs(n.x) + abs(n.y) + abs(n.z));
  vec2 o = n.z >= 0.0 ? n.xy : (1.0 - abs(n.yx)) * vec2(n.x >= 0.0 ? 1.0 : -1.0, n.y >= 0.0 ? 1.0 : -1.0);
  return o * 0.5 + 0.5;
}
`;

// ------------------------------------------------------------------------------------------------ tiles (G-pass)
export const TILE_VS = `#version 300 es
in vec2 aCorner;
uniform vec3 uTile;   // x0, y0 (map px), size (map px)
${VIEW_GLSL}
out vec2 vUV;
void main() {
  vUV = aCorner;
  gl_Position = vec4(mapToClip(uTile.xy + aCorner * uTile.z), 0.0, 1.0);
}`;

const TILE_FS_HEAD = `#version 300 es
precision highp float;
precision highp int;
in vec2 vUV;
uniform vec4 uSub;        // sub-rectangle of the texture (fallback to a coarser tile): offset, scale
uniform vec2 uDepthRangeT;
uniform vec2 uSyRef;      // the texture's depth reference: sy (m) of texel row 0's centre, and per row
const float SQ3 = 1.7320508075688772;
layout(location = 0) out vec4 oAlbedo;
layout(location = 1) out vec4 oNormal;
// depth in cm: stored relative to sqrt(3) * sy of the texel's row (v2/layers/common.py depth_ref)
// An empty pixel's depth: a turned camera's depths can all be negative (heading.ts), so empty is not "below 0".
const float NO_DEPTH = -1e30;
bool hasDepth(float d) { return d > -1e29; }
float decodeDepth(vec4 g, float dmin, int row) {
  float code = floor(g.r * 255.0 + 0.5) + floor(g.g * 255.0 + 0.5) * 256.0;
  if (code > 65534.5) return NO_DEPTH;
  return code + dmin + SQ3 * 100.0 * (uSyRef.x + float(row) * uSyRef.y);
}
float frag01(float dcm) { return (dcm - uDepthRangeT.x) / (uDepthRangeT.y - uDepthRangeT.x); }
`;

/** Layers 3-7: colour, geometry and class of one tile, into the G-buffer at the layer's own depth. */
export const LAYER_FS = TILE_FS_HEAD + `
uniform sampler2D uC;
uniform sampler2D uG;
uniform sampler2D uK;
uniform float uDmin;
uniform float uLayer;
uniform float uHasK;
uniform float uKStep;
void main() {
  vec2 uv = uSub.xy + vUV * uSub.zw;
  ivec2 p = clamp(ivec2(floor(uv * 512.0)), ivec2(0), ivec2(511));
  vec4 g = texelFetch(uG, p, 0);
  float dcm = decodeDepth(g, uDmin, p.y);
  if (!hasDepth(dcm)) discard;
  gl_FragDepth = frag01(dcm);
  float k = uHasK > 0.5 ? texelFetch(uK, p, 0).r : 0.0;
  float layer = uLayer;
  if (uLayer < 0.5) {                       // the merged set: k = layer * uKStep + class
    float kv = floor(k * 255.0 + 0.5);
    layer = floor(kv / uKStep);
    k = mod(kv, uKStep) / 255.0;
  }
  oAlbedo = vec4(texture(uC, uv).rgb, layer / 255.0);
  oNormal = vec4(g.b, g.a, k, 0.0);
}`;

/** Layer 5 while a cutaway is on (landmark-cutaways.md rule 5): as LAYER_FS, without the pixels of the buildings the
 * cutaways replace (by their id: the layer's id tile holds id << 8 | class, little-endian). */
export const CUT_LAYER_FS = LAYER_FS
  .replace("uniform float uHasK;", "uniform float uHasK;\nuniform sampler2D uI;\nuniform int uCutN;\nuniform float uCutIdx[16];")
  .replace("  if (!hasDepth(dcm)) discard;", `  if (!hasDepth(dcm)) discard;
  {
    vec4 iv = texelFetch(uI, p, 0);
    float obj = floor(iv.g * 255.0 + 0.5) + floor(iv.b * 255.0 + 0.5) * 256.0 + floor(iv.a * 255.0 + 0.5) * 65536.0;
    for (int i = 0; i < 16; i++) if (i < uCutN && obj == uCutIdx[i]) discard;
  }`);

/** Layers 1 and 2 together: the ground's colour times the relief's (a multiply layer), or the relief's walls. */
export const GROUND_FS = TILE_FS_HEAD + `
uniform sampler2D uGC; uniform sampler2D uGG; uniform sampler2D uGK; uniform float uGDmin; uniform float uGOn;
uniform sampler2D uRC; uniform sampler2D uRG; uniform sampler2D uRK; uniform float uRDmin; uniform float uROn;
uniform vec3 uPaper;
void main() {
  vec2 uv = uSub.xy + vUV * uSub.zw;
  ivec2 p = clamp(ivec2(floor(uv * 512.0)), ivec2(0), ivec2(511));
  float gd = NO_DEPTH, rd = NO_DEPTH;
  vec4 gg = vec4(0.0), rg = vec4(0.0);
  if (uGOn > 0.5) { gg = texelFetch(uGG, p, 0); gd = decodeDepth(gg, uGDmin, p.y); }
  if (uROn > 0.5) { rg = texelFetch(uRG, p, 0); rd = decodeDepth(rg, uRDmin, p.y); }
  if (!hasDepth(gd) && !hasDepth(rd)) discard;
  float rk = uROn > 0.5 ? floor(texelFetch(uRK, p, 0).r * 255.0 + 0.5) : 0.0;
  if (hasDepth(rd) && rk > 2.5 && (!hasDepth(gd) || rd <= gd)) {           // a wall face of the relief layer
    gl_FragDepth = frag01(rd);
    oAlbedo = vec4(texelFetch(uRC, p, 0).rgb, 2.0 / 255.0);
    oNormal = vec4(rg.b, rg.a, 0.0, 0.0);
    return;
  }
  vec3 base = hasDepth(gd) ? texture(uGC, uv).rgb : uPaper;
  if (hasDepth(rd) && rk > 0.5) base *= texture(uRC, uv).rgb;
  float d = hasDepth(gd) ? gd : rd;
  vec4 n = hasDepth(gd) ? gg : rg;
  gl_FragDepth = frag01(d);
  float k = hasDepth(gd) ? texelFetch(uGK, p, 0).r : 0.0;
  oAlbedo = vec4(base, (hasDepth(gd) ? 1.0 : 2.0) / 255.0);
  oNormal = vec4(n.b, n.a, k, 0.0);
}`;

// ------------------------------------------------------------------------------------------------ vehicles
export const VEH_VS = `#version 300 es
in vec3 aPos;           // unit cube corner (-0.5..0.5, -0.5..0.5, 0..1)
in vec3 aNrm;
in vec4 aInst;          // local E, N, z of the ground centre, heading (radians, from east, counter-clockwise)
in vec4 aSize;          // length, width, height, colour index
in float aTilt;         // the rise of its way along its heading (m per m): it lies along its way, its uprights upright
${CAM_GLSL}
${VIEW_GLSL}
uniform float uEps;
out vec3 vN;
flat out float vCol;
void main() {
  float c = cos(aInst.w), s = sin(aInst.w);
  vec3 l = vec3(aPos.x * aSize.x, aPos.y * aSize.y, aPos.z * aSize.z);
  vec3 w = vec3(aInst.x + l.x * c - l.y * s, aInst.y + l.x * s + l.y * c, aInst.z + l.z + aTilt * l.x);
  vec3 m = projectLocal(w);
  gl_Position = vec4(mapToClip(m.xy), depth01(m.z - uEps) * 2.0 - 1.0, 1.0);
  vec3 n = vec3(aNrm.x - aTilt * aNrm.z, aNrm.y, aNrm.z);
  vN = vec3(n.x * c - n.y * s, n.x * s + n.y * c, n.z);
  vCol = aSize.w;
}`;

export const VEH_FS = `#version 300 es
precision highp float;
in vec3 vN;
flat in float vCol;
uniform vec3 uColours[8];
layout(location = 0) out vec4 oAlbedo;
layout(location = 1) out vec4 oNormal;
${OCT_GLSL}
void main() {
  int i = int(vCol + 0.5);
  vec3 c = uColours[i];
  if (vN.z > 0.5) c = c * 0.92 + 0.08;          // the roof a touch lighter (paint, not light)
  oAlbedo = vec4(c, 8.0 / 255.0);
  oNormal = vec4(octEncode(normalize(vN)), 0.0, 0.0);
}`;

// ------------------------------------------------------------------------------------------------ models
/** A model of v2/layers/models.py, drawn where an instance stands: a vehicle (layer 12) or an event's object
 * (layer 13). It goes into the same buffers as the tiles (its paint, its normal, its part's class), so the light
 * pass lights it as it lights a house: nothing of the light is in the model. */
export const MODEL_VS = `#version 300 es
in vec3 aPos;           // metres in the model's frame: x forward, y left, z up
in vec3 aNrm;
in vec4 aCol;           // r g b, code (class + 16 * tint + 32 * turn: v2/layers/models.py)
in vec4 aInst;          // local E, N, z of the ground under its centre, heading (radians, from east, counter-clockwise)
in vec4 aTint;          // the instance's own colour (a tinted part's paint is this times aCol); w: its scale
in float aTilt;         // a vehicle: the rise of its way along its heading (m per m); a thing that stands: 0
${CAM_GLSL}
${VIEW_GLSL}
uniform float uEps;
// What turns (models.py, "What turns"): a model's turning parts, each a pivot (w: 1 the part turns about the axis,
// 2 it is carried round level by its anchor, 3 it waves: models.py wave_along), an axis (w: radians a second) and an
// anchor (a wave's length, amplitude and wave number). uClock: seconds.
uniform float uClock;
uniform vec4 uTurnP[16];
uniform vec4 uTurnA[16];
uniform vec4 uTurnQ[16];
out vec3 vN;
flat out vec3 vCol;
flat out float vClass;
vec3 about(vec3 v, vec3 k, float th) { return v * cos(th) + cross(k, v) * sin(th) + k * dot(k, v) * (1.0 - cos(th)); }
void main() {
  float c = cos(aInst.w), s = sin(aInst.w);
  float turn = floor(aCol.a / 32.0 + 0.001), code = aCol.a - turn * 32.0;
  vec3 at = aPos, nr = aNrm;
  if (turn > 0.5) {
    int i = int(turn) - 1;
    // each thing of a kind starts where its own place puts it: two roundabouts do not turn as one
    float th = uTurnA[i].w * (uClock + 40.0 * fract(sin(dot(aInst.xy, vec2(12.9898, 78.233))) * 43758.5453));
    vec3 P = uTurnP[i].xyz, k = uTurnA[i].xyz;
    if (uTurnP[i].w > 2.5) {
      vec3 W = uTurnQ[i].xyz;
      float x = at.x - P.x;
      at += k * (W.y * clamp(x / W.x, 0.0, 1.0) * sin(th - W.z * x));
    }
    else if (uTurnP[i].w < 1.5) { at = P + about(at - P, k, th); nr = about(nr, k, th); }
    else { vec3 q = uTurnQ[i].xyz - P; at += about(q, k, th) - q; }
  }
  vec3 l = at * (aTint.w > 0.0 ? aTint.w : 1.0);
  // a vehicle lies along its way: every point of it rises with the way under it, and its uprights stay upright
  vec3 w = vec3(aInst.x + l.x * c - l.y * s, aInst.y + l.x * s + l.y * c, aInst.z + l.z + aTilt * l.x);
  vec3 m = projectLocal(w);
  gl_Position = vec4(mapToClip(m.xy), depth01(m.z - uEps) * 2.0 - 1.0, 1.0);
  vec3 n = vec3(nr.x - aTilt * nr.z, nr.y, nr.z);
  vN = vec3(n.x * c - n.y * s, n.x * s + n.y * c, n.z);
  float tint = floor(code / 16.0 + 0.001);
  vClass = code - tint * 16.0;
  vCol = tint > 0.5 ? aCol.rgb * aTint.rgb : aCol.rgb;
}`;

export const MODEL_FS = `#version 300 es
precision highp float;
in vec3 vN;
flat in vec3 vCol;
flat in float vClass;
uniform float uLayer;   // 8: a vehicle; 9: an event's object
layout(location = 0) out vec4 oAlbedo;
layout(location = 1) out vec4 oNormal;
${OCT_GLSL}
void main() {
  oAlbedo = vec4(vCol, uLayer / 255.0);
  oNormal = vec4(octEncode(normalize(vN)), vClass / 255.0, 0.0);
}`;

// ------------------------------------------------------------------------------------------------ full screen
export const FULL_VS = `#version 300 es
in vec2 aCorner;
void main() { gl_Position = vec4(aCorner * 2.0 - 1.0, 0.0, 1.0); }`;

/** The cast shadows' march through the shadow height map (layer 9), and the place of a frame's pixel in the world.
 * The shadow pass and the light pass both use it: the same march as v2/layers/light.py shadow_ref, step for step. */
export const MARCH_GLSL = `
uniform sampler2D uHmA;
uniform sampler2D uHmB;
uniform highp sampler2D uHmTop;   // the height map's coarse tops (heightmap.ts): nothing in a block reaches r; g: it has a tree or a structure
uniform vec4 uHm;              // e0, n0 (local, relative to the camera origin), step, zbase
uniform ivec2 uHmSize;
uniform vec3 uHmUnits;         // building, tree, structure units (m)
uniform vec4 uMarch;           // t0, growth, steps, bias
uniform float uNormalOff;      // the march starts this far (m) off the surface, along its normal's level part
uniform float uHmTopCells;     // cells along a block of uHmTop
uniform float uZTop;
uniform vec4 uSources;         // terrain, buildings, trees, structures cast shadows (1/0)
uniform float uHmCover;        // the steps a cell's cover is stored in (0: a map without it, every cell whole)
uniform float uRefine;         // the points an interval of the march that may hold an edge is read at

${WORLD_GLSL}

// The shadow height map at q, read between its cells' centres (v2/layers/light.py hm_at): the terrain bilinear; a
// building or a structure where the four cells around q are more than half covered by one (their covers by their
// weights), at the covered parts' mean height; a tree where more than half of the four cells have one, at their
// mean heights (a crown's rim holds its bottom over its top, so the crown ends where the two meet). So the edge of
// what casts a shadow is a line where the thing's own edge is, not steps of a cell.
// Returns T (terrain), b (building top above it), t (tree top, bottom), s (structure top, bottom); 0 = none.
// second: read uHmB too (false where the block has no tree, no structure and no partly covered cell: t and s are
// then 0 and every building's cell is whole).
void hmAt(vec2 q, bool second, out float T, out float b, out vec2 t, out vec2 s) {
  vec2 g = (q - uHm.xy) / uHm.z - 0.5;
  ivec2 c0 = ivec2(floor(g));
  vec2 f = g - vec2(c0);
  T = 0.0;
  float pb = 0.0, pt = 0.0, ps = 0.0, hb = 0.0;
  vec2 ht = vec2(0.0), hs = vec2(0.0);
  for (int k = 0; k < 4; k++) {
    ivec2 o = ivec2(k & 1, k >> 1);
    ivec2 c = clamp(c0 + o, ivec2(0), uHmSize - 1);
    float w = (o.x == 1 ? f.x : 1.0 - f.x) * (o.y == 1 ? f.y : 1.0 - f.y);
    vec4 A = texelFetch(uHmA, c, 0);
    vec4 B = second ? texelFetch(uHmB, c, 0) : vec4(0.0);
    T += w * (uHm.w + (floor(A.r * 255.0 + 0.5) + floor(A.g * 255.0 + 0.5) * 256.0) / 100.0);
    float cb = 1.0, cs = 1.0;
    if (second && uHmCover > 0.0) {
      float code = floor(B.a * 255.0 + 0.5);
      cs = floor(code / 16.0);
      cb = (code - cs * 16.0) / uHmCover;
      cs /= uHmCover;
    }
    float bt = floor(A.b * 255.0 + 0.5) * uHmUnits.x;
    if (bt > 0.0) { pb += w * cb; hb += w * cb * bt; }
    float tt = floor(A.a * 255.0 + 0.5) * uHmUnits.y;
    if (tt > 0.0) { pt += w; ht += w * vec2(tt, floor(B.r * 255.0 + 0.5) * uHmUnits.y); }
    float st = floor(B.g * 255.0 + 0.5) * uHmUnits.z;
    if (st > 0.0) { ps += w * cs; hs += w * cs * vec2(st, floor(B.b * 255.0 + 0.5) * uHmUnits.z); }
  }
  b = pb > 0.5 ? hb / pb : 0.0;
  t = pt > 0.5 ? ht / pt : vec2(0.0);
  s = ps > 0.5 ? hs / ps : vec2(0.0);
}

// What a ray at height zr meets in a column of the map (light.py _met).
bool metAt(float T, float b, vec2 tr, vec2 st, float zr) {
  if (uSources.x > 0.5 && T > zr) return true;
  if (uSources.y > 0.5 && b > 0.0 && T + b > zr) return true;
  if (uSources.z > 0.5 && tr.x > 0.0 && T + tr.y < zr && T + tr.x > zr) return true;
  if (uSources.w > 0.5 && st.x > 0.0 && T + st.y < zr && T + st.x > zr) return true;
  return false;
}

// Whether a column holds something between the heights zlo and zhi (light.py _near): a ray that rises from zlo to
// zhi on its way to or from it may meet it between two steps.
bool nearAt(float T, float b, vec2 tr, vec2 st, float zlo, float zhi) {
  if (uSources.x > 0.5 && T > zlo) return true;
  if (uSources.y > 0.5 && b > 0.0 && T + b > zlo) return true;
  if (uSources.z > 0.5 && tr.x > 0.0 && T + tr.y < zhi && T + tr.x > zlo) return true;
  if (uSources.w > 0.5 && st.x > 0.0 && T + st.y < zhi && T + st.x > zlo) return true;
  return false;
}

// The march of v2/layers/light.py shadow_ref towards a light at direction L (above the horizon): the distance along
// the ground to the first thing in the way, or -1 where the light arrives. The march starts a little off the
// surface along its normal's level part (uNormalOff), so a wall is not shadowed by its own cells. Its steps grow
// with the distance, so an interval between two of them is read at uRefine points when the column at either end
// holds something between the ray's two heights there (a roof's edge, a crown's): the ray may pass through it
// between the steps. The first interval, from the surface itself, is not.
float marchTo(vec3 P, vec3 L, vec3 n) {
  vec2 h = normalize(L.xy);
  float tz = L.z / length(L.xy);
  float t = uMarch.x;
  int steps = int(uMarch.z);
  int refine = int(uRefine);
  vec2 p0 = P.xy + n.xy * uNormalOff;
  vec2 lo = uHm.xy, hi = uHm.xy + vec2(uHmSize) * uHm.z;
  // the step before: its distance, the ray's height there, and the lowest underside over the ray in its column (a
  // crown's or a deck's; none: far above). Of that column nothing else can be in the next interval's way: its
  // ground and its building were under the ray there, or the march had ended, and the ray rises.
  float tp = 0.0, zp = 0.0, underp = 1e9;
  for (int k = 0; k < 256; k++) {
    if (k >= steps) break;
    vec2 q = p0 + h * t;
    float zr = P.z + tz * t + uMarch.w;
    float zlo = k > 0 ? zp : zr;
    if (zlo > uZTop) break;
    // the cells are read only where something in the block could be in the ray's way since the step before (the
    // same shadows, fewer reads)
    vec2 top = vec2(-1e9, 0.0);
    if (q.x >= lo.x && q.y >= lo.y && q.x < hi.x && q.y < hi.y)
      top = texelFetch(uHmTop, ivec2(floor((q - uHm.xy) / (uHm.z * uHmTopCells))), 0).rg;
    bool read = top.r > zlo;
    bool edge = k > 0 && underp < zr;
    float under = 1e9;
    if (read) {
      float T, bt;
      vec2 tr, st;
      hmAt(q, top.g > 0.5, T, bt, tr, st);
      if (metAt(T, bt, tr, st, zr)) return t;
      if (k > 0 && !edge) edge = nearAt(T, bt, tr, st, zlo, zr);
      // what of this column the next interval has to ask of (nearAt of it, at the next step's heights)
      if (uSources.z > 0.5 && tr.x > 0.0 && T + tr.x > zr) under = T + tr.y;
      if (uSources.w > 0.5 && st.x > 0.0 && T + st.x > zr) under = min(under, T + st.y);
    }
    if (edge) {
      for (int j = 1; j < 32; j++) {
        if (j >= refine) break;
        float tj = mix(tp, t, float(j) / float(refine));
        vec2 qj = p0 + h * tj;
        if (qj.x < lo.x || qj.y < lo.y || qj.x >= hi.x || qj.y >= hi.y) continue;
        float Tj, bj;
        vec2 trj, stj;
        hmAt(qj, true, Tj, bj, trj, stj);
        if (metAt(Tj, bj, trj, stj, P.z + tz * tj + uMarch.w)) return t;
      }
    }
    tp = t; zp = zr; underp = under;
    t *= uMarch.y;
  }
  return -1.0;
}

`;

/** The shadow pass: for every pixel of the map (the vehicles are not in it yet), whether the light in effect (the
 * sun, or the moon at night) arrives, and if not, at which step of the march the thing casting the shadow was met
 * (the distance to it is uMarch.x * uMarch.y ^ step); beside it the pixel's depth and normal, which say what surface
 * the value is for. A shadow belongs to a place and a light, not to a frame: a pixel that showed the same surface in
 * the last frame keeps its value, and only the others are marched (compositor.md "Shadows are kept").
 *  uKeep 1: the view moved by whole pixels (uShift). A pixel keeps the value of the pixel it was, if the depth and
 *           the normal there are the same: it is the same point, so the value is the march's own. (The normal too:
 *           the march starts off the surface along it, and a coarse tile standing in for a tile that is loading can
 *           give the same depth with another normal.)
 *  uKeep 2: the view changed scale or moved by part of a pixel; the last frame is read at the nearest pixel and kept
 *           where its depth is within uTol. That is near, not exact: the compositor marches the whole frame again
 *           once the view rests. */
export const SHADOW_FS = `#version 300 es
precision highp float;
precision highp int;
uniform sampler2D uNormal;
uniform highp sampler2D uDepth;
uniform highp sampler2D uPrevDepth;   // the last frame's result: its depths
uniform sampler2D uPrevCast;          // and its values
${CAM_GLSL}
${VIEW_GLSL}
${OCT_GLSL}
${MARCH_GLSL}
uniform vec4 uLight;           // towards the light that casts (E, N, up); w: 1 when there is one
uniform int uKeep;             // 0: march every pixel; 1, 2: as above
uniform ivec2 uShift;          // uKeep 1: this frame's pixel was at this pixel + uShift in the last
uniform vec3 uPrevView;        // uKeep 2: the last frame's view (centre, scale)
uniform float uTol;            // uKeep 2: depths (0 to 1) this near are the same surface
layout(location = 0) out vec4 oDepth;   // r: the pixel's depth
layout(location = 1) out vec4 oCast;    // r: 0 lit, or (the march's step + 1) / 255; g, b: the pixel's normal as the G-buffer holds it
void main() {
  ivec2 fc = ivec2(gl_FragCoord.xy);
  float d01 = texelFetch(uDepth, fc, 0).r;
  vec2 no = texelFetch(uNormal, fc, 0).rg;
  oDepth = vec4(d01, 0.0, 0.0, 1.0);
  if (d01 >= 1.0 || uLight.w < 0.5) { oCast = vec4(0.0, no, 1.0); return; }
  if (uKeep > 0) {
    ivec2 q = fc + uShift;
    if (uKeep == 2) {
      vec2 s = (fragToMap(gl_FragCoord.xy) - uPrevView.xy) * uPrevView.z + uSize * 0.5;
      q = ivec2(floor(vec2(s.x, uSize.y - s.y)));
    }
    if (q.x >= 0 && q.y >= 0 && q.x < int(uSize.x) && q.y < int(uSize.y)) {
      float wasD = texelFetch(uPrevDepth, q, 0).r;
      vec4 was = texelFetch(uPrevCast, q, 0);
      bool same = uKeep == 1 ? wasD == d01 && all(lessThan(abs(was.gb - no), vec2(0.002))) : abs(wasD - d01) <= uTol;
      if (same) { oDepth.r = wasD; oCast = was; return; }
    }
  }
  float t = marchTo(worldAt(gl_FragCoord.xy, d01), uLight.xyz, octDecode(no));
  oCast = vec4(t < 0.0 ? 0.0 : (floor(log(t / uMarch.x) / log(uMarch.y) + 0.5) + 1.0) / 255.0, no, 1.0);
}`;

/** Layer 9 (light: sun shading, cast shadows from the height map, sky grade) and layer 11 (seasons, snow). */
export const LIGHT_FS = `#version 300 es
precision highp float;
precision highp int;
uniform sampler2D uAlbedo;
uniform sampler2D uNormal;
uniform highp sampler2D uDepth;
${CAM_GLSL}
${VIEW_GLSL}
${OCT_GLSL}
${MARCH_GLSL}
uniform sampler2D uShadow;     // the shadow pass's result (SHADOW_FS oCast)
uniform sampler2D uDyn;        // the shadows of the vehicles and of an event's objects (CAST_FS): how dark, 0 to 1
uniform float uDynOn;
uniform vec4 uWind;            // the trees in the wind: sway (screen px, at most 1), the clock (s), strength (0 to 1), 1: on
uniform sampler2D uFlow;       // the water's flow (v2/layers/flow.py): direction E, N; speed; 0 no water, else 1 + white water
uniform vec4 uFlowBox;         // the grid's south-west corner (local E, N) and one over its width and height (m)
uniform vec4 uWater;           // seconds, the fastest water's speed (m/s), the seconds a streak lives, 0: no moving water
uniform vec4 uWaterLook;       // a streak's length and width (m), how much lighter a light streak is, how much darker a dark one
uniform vec4 uWaterMore;       // white water's strength, still water's share of the streaks; the pixel sizes (m) from which and at which the streaks are gone
uniform int uShadowOf;         // the light it holds: 1 the sun, 2 the moon, 0 none (every pixel is marched here)
uniform vec4 uSun;             // sun vector (E, N, up), elevation (deg)
uniform vec4 uLightK;          // wrap, ambient, direct
uniform vec3 uSunTint;
uniform vec3 uAmbTint;
uniform vec3 uShade;           // the sky's light where the sun does not reach, as a share of the ambient: ground, roofs, trees
uniform vec3 uWallShade;       // the same on an upright face of a building or a structure (light off the ground reaches it)
uniform vec3 uBare;            // .x: 1 while the broadleaved trees are leafless (a bare crown is no cover: snow lies under it); .y, .z: how much of the snow lies on a model, on a way
uniform vec3 uTwinkle;         // a festive bulb: its least light, how fast it twinkles (radians a second), the clock (s)
uniform vec4 uToon;            // the sun's light in steps: lit above .y, half lit (.z) above .x, else none; .w the least on a roof or a tree
uniform vec3 uToonEdge;        // on lying ground a step is spread .x either side of it (0: a step there too); lying: the normal's upward part from .y (not at all) to .z (wholly)
uniform float uPale;           // how fast a colour brighter than the screen's white turns pale
uniform vec4 uMoon;            // the night's moon: vector (E, N, up), strength (0 with the sun up)
uniform vec4 uMoonTint;        // colour, and how much of the moon's light its cast shadows take away
uniform vec4 uFill;            // the low sun's light coming back from the sky opposite it: vector, strength (0 by day)
uniform vec3 uFillTint;
uniform vec4 uSoft;            // long shadows fade with the distance to what casts them: strength (0 by day), from m,
                               // to m; w: how much the night takes out of the colours
uniform float uLightOn;
uniform vec4 uWeather;         // weather.ts: clouds (0 to 1), wet ground, fog, and how light the day is (0 night, 1 day)
uniform vec3 uSeasonTree;
uniform vec3 uSeasonGreen;
uniform float uSeasonSat;
uniform float uWinter;
uniform float uSnow;
uniform float uSnowCos;
uniform vec3 uPaper;
uniform vec3 uTrunk;
uniform int uDebug;            // 0 normal, 1 albedo, 2 layer, 3 shadow, 4 depth, 5 normal
out vec4 oColor;

// How far the thing is that casts a shadow here from a light (which: 1 the sun, 2 the moon) at direction L, or -1:
// the shadow pass's value where it holds that light. A vehicle's pixel (layer 8) is not in it (what is kept is the
// map's, without what moves), so it is marched here.
float castFar(vec3 P, vec3 L, vec3 n, int layer, int which) {
  if (uShadowOf == which && layer != 8) {
    float step = floor(texelFetch(uShadow, ivec2(gl_FragCoord.xy), 0).r * 255.0 + 0.5);
    return step < 0.5 ? -1.0 : uMarch.x * pow(uMarch.y, step - 1.0);
  }
  return marchTo(P, L, n);
}

bool covered(vec3 P) {          // something above this point (a crown, a deck, a roof): no snow under it
  ivec2 c = ivec2(floor((P.xy - uHm.xy) / uHm.z));
  if (c.x < 0 || c.y < 0 || c.x >= uHmSize.x || c.y >= uHmSize.y) return false;
  vec4 A = texelFetch(uHmA, c, 0);
  vec4 B = texelFetch(uHmB, c, 0);
  float T = uHm.w + (floor(A.r * 255.0 + 0.5) + floor(A.g * 255.0 + 0.5) * 256.0) / 100.0;
  float tree = B.r > A.a ? 0.0 : floor(A.a * 255.0 + 0.5) * uHmUnits.y;   // a crown's rim (bottom over top) is no cover
  if (uBare.x > 0.5) tree = 0.0;                                         // a leafless crown is no cover
  float top = max(max(floor(A.b * 255.0 + 0.5) * uHmUnits.x, tree), floor(B.g * 255.0 + 0.5) * uHmUnits.z);
  return top > 0.0 && T + top > P.z + 1.0;
}

vec3 saturate3(vec3 c, float s) { float l = dot(c, vec3(0.2126, 0.7152, 0.0722)); return mix(vec3(l), c, s); }

// Moving water (layer 3): the art's water is flat and still, and the viewer moves it (the owner, 1 Dec 2026:
// "water effect and current?"). Streaks of lighter and darker water, long the way the water flows and thin across
// it, drift downstream at the water's speed there: fastest in the middle, slow by the banks, still in a pond.
// A streak lives for uWater.z seconds: two sets of them, half a life apart, each fading in and out as it drifts,
// so the drift never has to jump back. Under a weir the water is white. All of it is the water's own colour made
// lighter or darker, before the light: a shadow on the water is a shadow on the streaks too.
float wHash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float wNoise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(wHash(i), wHash(i + vec2(1.0, 0.0)), f.x), mix(wHash(i + vec2(0.0, 1.0)), wHash(i + vec2(1.0, 1.0)), f.x), f.y);
}
float wStreaks(vec2 q, vec2 d) {
  vec2 s = vec2(dot(q, d) / uWaterLook.x, dot(q, vec2(-d.y, d.x)) / uWaterLook.y);
  return wNoise(s) * 0.62 + wNoise(s * 2.13 + 7.1) * 0.38;
}
vec3 waterLook(vec3 c, vec3 P) {
  vec4 f = texture(uFlow, (P.xy - uFlowBox.xy) * uFlowBox.zw);
  if (f.a < 0.002) return c;
  float fade = 1.0 - smoothstep(uWaterMore.z, uWaterMore.w, uMpp / uView.z);      // a pixel too big for a streak: none
  if (fade <= 0.0) return c;
  vec2 d = f.rg * 2.0 - 1.0;
  float sp = f.b, len = length(d);
  float still = sp < 0.02 || len < 0.2 ? 1.0 : 0.0;
  d = still > 0.5 ? vec2(0.94, 0.34) : d / len;
  float ph0 = fract(uWater.x / uWater.z), ph1 = fract(uWater.x / uWater.z + 0.5);
  float w0 = 1.0 - abs(ph0 * 2.0 - 1.0);
  // still water: its streaks barely stir, and fewer show
  vec2 drift = d * (still > 0.5 ? 0.12 : sp) * uWater.y * uWater.z;
  float n = mix(wStreaks(P.xy - drift * (ph1 - 0.5) + 31.7, d), wStreaks(P.xy - drift * (ph0 - 0.5), d), w0);
  float k = fade * (still > 0.5 ? uWaterMore.y : 1.0);
  c = mix(c, min(c * 1.3 + 0.07, vec3(1.0)), smoothstep(0.60, 0.66, n) * uWaterLook.z * k);
  c *= 1.0 - smoothstep(0.40, 0.34, n) * uWaterLook.w * k;
  float foam = (f.a * 255.0 - 1.0) / 254.0;
  if (foam > 0.01) c = mix(c, vec3(0.93, 0.96, 0.98), fade * uWaterMore.x * foam * smoothstep(0.30, 0.55, n + foam * 0.35));
  return c;
}

void main() {
  ivec2 fc = ivec2(gl_FragCoord.xy);
  float d01 = texelFetch(uDepth, fc, 0).r;
  if (d01 >= 1.0) { oColor = vec4(uPaper, 1.0); return; }
  vec4 alb = texelFetch(uAlbedo, fc, 0);
  vec4 nk = texelFetch(uNormal, fc, 0);
  int layer = int(floor(alb.a * 255.0 + 0.5));
  int k = int(floor(nk.b * 255.0 + 0.5));
  vec3 n = octDecode(nk.rg);
  float dm = (uDepthRange.x + d01 * (uDepthRange.y - uDepthRange.x)) / 100.0;
  vec3 P = worldAt(gl_FragCoord.xy, d01);
  vec3 c = alb.rgb;
  if (uDebug == 1) { oColor = vec4(c, 1.0); return; }
  // red: the layer (8 and over as 8), green: the class, blue: an event's object (layer 9)
  if (uDebug == 2) { oColor = vec4(float(layer) / 8.0, float(k) / 16.0, layer == 9 ? 1.0 : 0.0, 1.0); return; }
  if (uDebug == 4) { oColor = vec4(vec3(fract(dm / 10.0)), 1.0); return; }
  if (uDebug == 5) { oColor = vec4(n * 0.5 + 0.5, 1.0); return; }
  if (layer == 3 && uWater.w > 0.5) c = waterLook(c, P);
  // layer 11: seasons change only trees and green ground; snow on up-facing, uncovered surfaces
  bool crown = layer == 7 && k >= 1 && k <= 4;
  bool green = layer == 1 && k >= 6 && k <= 12;
  // The wind in the trees (the owner, 4 Dec 2026: "a subtle wind movement animation for trees"): gusts run over the
  // crowns by their place in the world, slowly; in them the leaves move, fast and small. A crown's pixel takes a little
  // of its neighbour's colour across the wind (a crown's own neighbour only) and lightens and darkens a little.
  if (crown && uWind.w > 0.5) {
    // Each tree moves by itself (the owner, 31 Dec 2026: "unified movement of trees are a bit bad"): its own beat, strength
    // and way, by its number (three/shaders.ts TUFT_FS; a tile has none: by its place). Tufts lag behind each other.
    float own = nk.a > 0.0 ? nk.a : fract(sin(dot(floor(P.xy / 7.0), vec2(12.9898, 78.233))) * 43758.5453);
    vec4 o4 = fract(own * vec4(37.17, 91.73, 153.31, 211.97));
    float tuft = fract(sin(dot(floor(P / 1.3), vec3(12.9898, 78.233, 37.719))) * 43758.5453), T = uWind.y;
    // gusts cross the city at three paces in three ways, so no front of them is straight or comes back
    float gust = clamp(0.5 + 0.3 * sin(P.x * 0.045 + P.y * 0.03 - T * 0.9) + 0.25 * sin(P.y * 0.052 - P.x * 0.021 + T * 0.37) + 0.2 * sin(P.x * 0.11 - P.y * 0.07 - T * 1.31), 0.0, 1.0);
    float sway = 0.62 * sin(T * (0.8 + 1.7 * o4.x + uWind.z) + 6.2832 * o4.y) + 0.38 * sin(T * (2.0 + 2.3 * o4.z) + 6.2832 * o4.w + 2.4 * tuft + P.z * 0.4);
    sway *= (0.25 + 0.75 * gust) * (0.6 + 0.8 * o4.z) * (k == 3 ? 0.55 : 1.0);              // (a conifer is stiff)
    // the crown's colour from where the wind has moved it: that far upwind in the same tree, the part pixel blended
    vec2 off = uWind.x * sway * vec2(1.0, 0.7 * (o4.x - 0.5)), fo = floor(off), fr = off - fo;
    vec3 s4[4] = vec3[4](c, c, c, c);
    for (int j = 0; j < 4; j++) {
      ivec2 q = fc - ivec2(fo) - ivec2(j & 1, j >> 1);
      vec4 a2 = texelFetch(uAlbedo, q, 0), n2 = texelFetch(uNormal, q, 0);
      int k2 = int(floor(n2.b * 255.0 + 0.5));
      if (int(floor(a2.a * 255.0 + 0.5)) == 7 && k2 >= 1 && k2 <= 4 && n2.a == nk.a) s4[j] = a2.rgb;
    }
    c = mix(mix(s4[0], s4[1], fr.x), mix(s4[2], s4[3], fr.x), fr.y);
    c *= 1.0 + 0.12 * uWind.z * sway;
  }
  if (crown && k == 3) {
    // a conifer keeps its needles and their green the year round (it was turned gold in autumn with the rest)
  } else if (crown) {
    c = saturate3(c * uSeasonTree, uSeasonSat);
    if (uWinter > 0.5) c = mix(uTrunk, c, 0.3);
  } else if (green) {
    c = saturate3(c * uSeasonGreen, uSeasonSat);
  }
  c = clamp(c, 0.0, 1.0);
  // snow lies on what faces up and has nothing over it; not on a vehicle nor on water; thinly on what stands for a
  // season (a chalet's roof keeps its colour under it) and on the ways, which are cleared (a street stays a street)
  bool snowy = uSnow > 0.5 && n.z > uSnowCos && layer != 8 && layer != 3 && !covered(P);
  if (snowy) c = mix(c, vec3(0.96, 0.97, 1.0), 0.85 * (layer == 9 ? uBare.y : layer == 4 ? uBare.z : 1.0));
  // after rain the ground that lies is wet: darker and a little cooler (what has a roof over it stays dry)
  if (uWeather.y > 0.0 && !snowy && layer >= 1 && layer <= 4 && n.z > 0.5 && !covered(P))
    c *= mix(vec3(1.0), vec3(0.72, 0.76, 0.84), uWeather.y);
  float sh = 0.0;        // in the sun's cast shadow (1) or not (0): the mask the checks compare (debug 3)
  float far = -1.0;      // how far away the thing casting it is (m along the ground)
  if (uLightOn > 0.5 || uDebug == 3) {
    if (uSun.w <= 0.0) sh = 1.0;
    else { far = castFar(P, uSun.xyz, n, layer, 1); sh = far >= 0.0 ? 1.0 : 0.0; }
  }
  if (uDebug == 3) { oColor = vec4(vec3(1.0 - sh), 1.0); return; }
  if (uLightOn < 0.5) { oColor = vec4(c, 1.0); return; }
  // the shadow of a vehicle or of an event's object: with the map's own, one shadow (and near what casts it)
  // (the mask holds how dark it is: 1 a standing thing's, less a moving thing's, which is lighter and short)
  float dyn = uDynOn > 0.5 && uSun.w > 0.0 ? texelFetch(uDyn, fc, 0).r : 0.0;
  // a low sun's long shadows are soft: the further the thing that casts one, the more light it lets round (none of
  // this by day: uSoft.x is 0 above the golden hour)
  if (far >= 0.0) sh = 1.0 - uSoft.x * smoothstep(uSoft.y, uSoft.z, far);
  sh = max(sh, dyn);
  vec3 sv = uSun.xyz;
  float L = clamp((dot(n, sv) + uLightK.x) / (1.0 + uLightK.x), 0.0, 1.0);
  // a cartoon's light: a face is lit, half lit or not. A face has one tilt; ground that lies has a tilt of its own at
  // every pixel, and a step there is a contour round every hollow (blotches, whenever the sun stands near a step:
  // all day in winter). On lying ground (layers 1 to 4, the less the steeper: a cliff is a face) each step is spread
  // uToonEdge.x either side of it.
  float edge = layer >= 1 && layer <= 4 ? uToonEdge.x * smoothstep(uToonEdge.y, uToonEdge.z, n.z) : 0.0;
  if (edge > 0.001)
    L = uToon.z * smoothstep(uToon.x - edge, uToon.x + edge, L) + (1.0 - uToon.z) * smoothstep(uToon.y - edge, uToon.y + edge, L);
  else L = L > uToon.y ? 1.0 : (L > uToon.x ? uToon.z : 0.0);
  float up = clamp(uSun.w / 2.0, 0.0, 1.0);          // the sun's own light is gone at the horizon
  bool upright = abs(n.z) < 0.5 && (layer == 5 || layer == 6 || layer == 9);
  float t = L * (1.0 - sh);
  if (((layer == 5 || layer == 9) && !upright) || layer == 7) t = max(t, uToon.w);     // a roof or a crown in shadow keeps its colour
  // under clouds the sun's own light is mostly gone, and with it its shadows: the sky lights everything evenly
  float direct = uLightK.z * t * up * (1.0 - 0.8 * uWeather.x);
  vec3 amb = uLightK.y * uAmbTint * mix(vec3(1.0), upright ? uWallShade : uShade, (1.0 - t) * up * (1.0 - 0.85 * uWeather.x))
           * (1.0 + 0.22 * uWeather.x * up);
  c = mix(vec3(dot(c, vec3(0.2126, 0.7152, 0.0722))), c, 1.0 - 0.3 * uWeather.x);
  vec3 light = amb + uSunTint * direct;
  if (uFill.w > 0.0)                         // golden hour: the faces turned away from the sun are not left flat
    light += uFillTint * (uFill.w * clamp((dot(n, uFill.xyz) + uLightK.x) / (1.0 + uLightK.x), 0.0, 1.0));
  if (uMoon.w > 0.0) {                       // night: moonlight from one side, so roofs, walls and ground differ
    float Lm = clamp((dot(n, uMoon.xyz) + uLightK.x) / (1.0 + uLightK.x), 0.0, 1.0);
    float shm = castFar(P, uMoon.xyz, n, layer, 2) >= 0.0 ? uMoonTint.a : 0.0;
    light += uMoonTint.rgb * (uMoon.w * Lm * (1.0 - shm));
    c = mix(c, vec3(dot(c, vec3(0.2126, 0.7152, 0.0722))), uSoft.w);
  }
  // a colour brighter than the screen can show keeps its hue: it is brought back to white's level and turned paler by
  // how far over it was (cut off channel by channel, a sunlit cream wall would turn lemon)
  vec3 lit = c * light;
  float top = max(lit.r, max(lit.g, lit.b));
  if (top > 1.0) lit = mix(lit / top, vec3(1.0), clamp((top - 1.0) * uPale, 0.0, 1.0));
  // a model's lamps (v2/layers/models.py CLASSES): a head or tail lamp, a blue lamp and an event's lights shine by
  // their own paint once the sun is low; a tram's or a train's windows are lit from inside
  if (layer >= 8 && k >= 2) {
    float on = 1.0 - clamp((uSun.w - 1.0) / 5.0, 0.0, 1.0);
    if (k == 7) {
      // a festive bulb twinkles: each by its own place, between twinkle.x and 1 of its light
      float h = fract(sin(dot(floor(P.xy * 3.0) + floor(P.z * 3.0) * 7.0, vec2(12.9898, 78.233))) * 43758.5453);
      on *= uTwinkle.x + (1.0 - uTwinkle.x) * (0.5 + 0.5 * sin(uTwinkle.z * (uTwinkle.y + 3.0 * h) + 6.2832 * h));
    }
    if (k == 4) lit = mix(lit, vec3(1.0, 0.87, 0.6), on * 0.9);
    else lit = mix(lit, min(alb.rgb * 1.25, vec3(1.0)), on);
  }
  oColor = vec4(lit, 1.0);
}`;

/** The light pass while a cutaway is on (landmark-cutaways.md rule 3, the owner's decision of 13 Nov 2026): as
 * LIGHT_FS, but an opening's pixels (layer 5, a class of uOpenMask: the cut and the inside faces) get the sky's
 * light only, uOpen, the same on every face: no cast shadow, and no sun, fill or moon by the face's direction. The
 * hour's colour is in uOpen, and the night takes its share out of the colours as everywhere. With no cutaway on the
 * viewer uses LIGHT_FS itself, untouched. */
export const LIGHT_CUT_FS = LIGHT_FS
  .replace("uniform float uLightOn;", "uniform float uLightOn;\nuniform int uOpenMask;\nuniform vec3 uOpen;")
  .replace("  if (uLightOn < 0.5) { oColor = vec4(c, 1.0); return; }", `  if (uLightOn < 0.5) { oColor = vec4(c, 1.0); return; }
  if (layer == 5 && k < 31 && ((uOpenMask >> k) & 1) == 1) {
    if (uMoon.w > 0.0) c = mix(c, vec3(dot(c, vec3(0.2126, 0.7152, 0.0722))), uSoft.w);
    oColor = vec4(c * uOpen, 1.0);
    return;
  }`);

// ------------------------------------------------------------------------------------------------ night (layer 10)
export const WIN_VS = `#version 300 es
in vec2 aCorner;
in float aRow;
in vec4 aA;              // x, y, z, ux
in vec4 aB;              // uy, height, building, code (v2/layers/data.py: 8 to 13 a church's window, 16 never lit)
${CAM_GLSL}
${VIEW_GLSL}
uniform float uEps;
uniform vec4 uLit;       // homes share, shops share, seed, hour
uniform float uGrow;     // 0: the window itself; > 0: its halo, the rectangle grown by this share of its size each way
out vec2 vUV;
flat out float vKind;
flat out vec3 vArch;     // a church's window: its width and height (m), and a seed for its panes
float hash(float n) { return fract(sin(n * 12.9898 + uLit.z * 78.233) * 43758.5453); }
void main() {
  float id = aRow;
  float code = aB.w;
  float shop = code >= 3.5 ? 1.0 : 0.0;
  float kind = mod(code, 4.0);
  float share = kind > 1.5 ? uLit.y : (kind > 0.5 ? uLit.x * 0.6 : uLit.x);
  // a building's windows are lit together by floor more often than not (a family's rooms)
  float floorKey = floor(aA.z / 3.0);
  float r = hash(id) * 0.6 + hash(aB.z * 31.0 + floorKey) * 0.4;
  // a place of worship (layer-10 rule 5): lit or dark as a whole building, as often as a home's window; no halo
  bool church = code > 7.5;
  if (church) { r = uGrow > 0.0 ? 2.0 : hash(aB.z * 57.0 + 11.0); share = uLit.x; }
  if (r > share || code > 15.5) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
  vec2 q = aCorner + (aCorner * 2.0 - 1.0) * uGrow;          // the halo lies in the wall's own plane
  vec3 w = vec3(aA.x + aA.w * q.x, aA.y + aB.x * q.x, aA.z + aB.y * q.y);
  vec3 m = projectLocal(w);
  gl_Position = vec4(mapToClip(m.xy), depth01(m.z - uEps) * 2.0 - 1.0, 1.0);
  vUV = q;
  vKind = church ? code : kind + shop * 4.0;
  vArch = vec3(length(vec2(aA.w, aB.x)), aB.y, hash(id));
}`;

/** The windows while a cutaway is on: as WIN_VS, without those of a replaced building that stood in its slice
 * (uCutSlice: the building's index and the slice's floor; uCutHalf: six half-planes of local E, N per slice). */
export const WIN_CUT_VS = WIN_VS
  .replace("uniform float uGrow;", "uniform float uGrow;\nuniform int uCutN;\nuniform vec4 uCutSlice[8];\nuniform vec3 uCutHalf[48];\n")
  .replace("  vec2 q = aCorner + ", `  {
    vec3 mid = vec3(aA.x + aA.w * 0.5, aA.y + aB.x * 0.5, aA.z + aB.y * 0.5);
    for (int i = 0; i < 8; i++) {
      if (i >= uCutN) break;
      if (aB.z != uCutSlice[i].x || mid.z <= uCutSlice[i].y) continue;
      bool inside = true;
      for (int j = 0; j < 6; j++) { vec3 h = uCutHalf[i * 6 + j]; if (!(h.x * mid.x + h.y * mid.y > h.z)) inside = false; }
      if (inside) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
    }
  }
  vec2 q = aCorner + `);

export const WIN_FS = `#version 300 es
precision highp float;
in vec2 vUV;
flat in float vKind;
flat in vec3 vArch;
uniform vec3 uWarm;
uniform float uNight;
uniform float uGrow;
uniform float uHalo;
uniform vec3 uStained[4];  // the stained glass's colours (palette buildings.stained_*)
uniform float uChurch;     // how strongly a lit church's windows glow (light.json night.church_glow)
uniform float uChurchOnly; // 1: the art style has lit the other windows itself (style.ts)
uniform float uChurchWarm; // the share of the warm light behind the glass in a pane's colour (night.church_warm)
out vec4 oColor;
void main() {
  if (vKind > 7.5) {                         // a church's window: a glow of stained glass inside its stone
    // kinds (v2/layers/data.py): 8, 9 a lancet (round, pointed), 10, 11 a traceried window, 12 a rose, 13 an
    // oculus. The stone (frame, mullion, tracery, spokes) is not glass and is left dark, as art_a.py draws it
    float W = vArch.x, H = vArch.y;
    vec2 q = vUV * vArch.xy;
    float h;                                  // the pane's own number
    bool lead = false;
    if (vKind > 11.5) {                       // rose, oculus: spokes from the hub, a ring, spokes between
      bool rose = vKind < 12.5;
      float R = 0.5 * W, r = distance(q, vec2(R, 0.5 * H));
      if (R - r < 0.12) discard;
      float n = rose ? (W >= 3.4 ? 12.0 : 8.0) : 4.0, stp = 6.2831853 / n;
      bool outer = rose && r > 0.58 * R;
      float ang = atan(q.y - 0.5 * H, q.x - R) + 3.14159265 + (outer ? 0.5 * stp : 0.0);
      float a2 = mod(ang, stp);
      if (r * sin(min(a2, stp - a2)) < (rose ? 0.055 : 0.05)) discard;
      if (rose && (abs(r - 0.58 * R) < 0.06 || r < 0.13 * R)) discard;
      h = fract(sin(dot(vec3(floor(ang / stp), outer ? 7.0 : 3.0, vArch.z * 97.0), vec3(12.9898, 78.233, 37.719))) * 43758.5453);
    } else {
      bool pointed = mod(vKind, 2.0) > 0.5;
      bool traceried = vKind > 9.5;
      float ts = H - (pointed ? 0.8660254 : 0.5) * W;
      float d = q.y > ts ? (pointed ? W - max(distance(q, vec2(0.0, ts)), distance(q, vec2(W, ts))) : 0.5 * W - distance(q, vec2(0.5 * W, ts)))
                         : min(q.x, W - q.x);
      if (d < 0.12 || q.y < 0.1) discard;     // its stone frame is not glass
      float row = floor(q.y / 0.45), col = floor(q.x / (0.5 * W));
      float fy = fract(q.y / 0.45);
      lead = fy < 0.05 || fy > 0.95;
      if (traceried) {
        float Ws = 0.5 * W, sl = q.x < Ws ? q.x : q.x - Ws;
        float dsub = pointed ? Ws - max(distance(vec2(sl, q.y), vec2(0.0, ts)), distance(vec2(sl, q.y), vec2(Ws, ts)))
                             : 0.5 * Ws - distance(vec2(sl, q.y), vec2(0.5 * Ws, ts));
        bool inSub = q.y > ts ? dsub > 0.05 : abs(q.x - Ws) > 0.1;
        vec2 c0 = vec2(Ws, ts + (pointed ? 0.5 : 1.0 / 3.0) * W);
        bool inTop = distance(q, c0) < (pointed ? 0.16 : 1.0 / 6.0) * W - 0.04;
        if (!inSub && !inTop) discard;        // the mullion and the tracery
        col = floor(q.x / (0.25 * W));
        if (inTop) { row = 900.0 + floor((atan(q.y - c0.y, q.x - c0.x) + 3.14159265) / 1.5707963); lead = false; }
        else lead = lead || abs(sl - 0.5 * Ws) < 0.022;
      } else {
        lead = lead || abs(q.x - 0.5 * W) < 0.04;
      }
      h = fract(sin(dot(vec3(row, col, vArch.z * 97.0), vec3(12.9898, 78.233, 37.719))) * 43758.5453);
    }
    // lit from inside: each pane its stained colour, lifted by the warm light behind it; lead lines stay dark
    vec3 c = mix(uStained[int(min(h * 4.0, 3.0))], uWarm, uChurchWarm) * (0.85 + 0.3 * fract(h * 7.31));
    oColor = vec4(c * ((lead ? 0.2 : 1.0) * uChurch * uNight), 1.0);
    return;
  }
  if (uGrow > 0.0) {                         // the halo: warm light on the wall round the window, fading out
    vec2 d = max(max(-vUV, vUV - 1.0), 0.0) / uGrow;
    float r = length(d);
    if (r >= 1.0 || (uChurchOnly > 0.5 && r <= 0.0)) discard;
    float a = (1.0 - r) * (1.0 - r);
    oColor = vec4(uWarm * vec3(1.0, 0.78, 0.5) * (uHalo * a * uNight), 1.0);
    return;
  }
  if (uChurchOnly > 0.5) discard;
  vec2 e = min(vUV, 1.0 - vUV);
  float frame = smoothstep(0.0, 0.12, min(e.x, e.y));
  vec3 c = uWarm * (0.75 + 0.25 * frame);
  if (mod(vKind, 4.0) > 1.5) c = mix(uWarm, vec3(1.0, 0.95, 0.85), 0.35);
  oColor = vec4(c * uNight, 1.0);
}`;

export const LAMP_VS = `#version 300 es
in vec2 aCorner;
in vec3 aP;
${CAM_GLSL}
${VIEW_GLSL}
uniform float uEps;
uniform float uRadius;    // device px
out vec2 vUV;
void main() {
  vec3 m = projectLocal(aP);
  vec2 clip = mapToClip(m.xy);
  vec2 off = (aCorner * 2.0 - 1.0) * uRadius / uSize * 2.0;
  gl_Position = vec4(clip + off, depth01(m.z - uEps) * 2.0 - 1.0, 1.0);
  vUV = aCorner * 2.0 - 1.0;
}`;

export const LAMP_FS = `#version 300 es
precision highp float;
in vec2 vUV;
uniform vec3 uWarm;
uniform float uNight;
out vec4 oColor;
void main() {
  float r = length(vUV);
  if (r > 1.0) discard;
  float a = exp(-r * r * 4.0) * 0.55 * (1.0 - r) + smoothstep(0.1, 0.0, r) * 0.6;
  oColor = vec4(uWarm * a * uNight, 1.0);
}`;

/**
 * The shadows of what the shadow height map does not hold: the vehicles, which move, and an event's objects,
 * which come and go with the day (the owner, 1 Dec 2026: "shadows should cast on everything"). Each is its box
 * (a fir: a cone in its box). A rectangle of the screen is drawn over all that its shadow can reach; a pixel in
 * it is in the shadow when the way from the surface it shows to the sun passes through the box. So the shadow
 * lies on whatever is there: the road, a slope, a wall, the next vehicle. The result is a mask the light pass
 * takes with the map's own shadow (one shadow, never two on top of each other).
 */
export const CAST_VS = `#version 300 es
in vec2 aCorner;
in vec4 aA;              // the box: local E, N of its middle, z of its foot, heading
in vec4 aB;              // its length, width and height (m); its shape (0 a box, 1 a cone on its foot, 2 a box that moves, 4 one high in the air)
${CAM_GLSL}
${VIEW_GLSL}
uniform vec3 uSunV;      // towards the sun
uniform float uReach;    // the longest shadow drawn (m along the ground)
uniform vec4 uMoving;    // what moves: its shadow's share of a full one, its length in its own heights, from which share of that it fades; w: a thing of rods and air's share
flat out vec4 vA;
flat out vec4 vB;
void main() {
  float c = cos(aA.w), s = sin(aA.w);
  // how far along the sun's ray the top's shadow is thrown, on ground up to 2 m lower than the foot
  float reach = aB.w > 1.5 && aB.w < 2.5 ? min(uReach, uMoving.y * aB.z) : uReach;
  float k = min((aB.z + 2.0) / max(uSunV.z, 1e-3), reach / max(length(uSunV.xy), 1e-3));
  if (aB.w > 3.5) k = 220.0 / max(uSunV.z, 1e-3);      // (down to the valleys' floor)
  vec2 lo = vec2(1e9), hi = vec2(-1e9);
  for (int i = 0; i < 8; i++) {
    vec2 l = vec2((i & 1) == 0 ? -0.5 : 0.5, (i & 2) == 0 ? -0.5 : 0.5) * aB.xy;
    vec3 p = vec3(aA.x + l.x * c - l.y * s, aA.y + l.x * s + l.y * c, aA.z + ((i & 4) == 0 ? 0.0 : aB.z));
    vec2 m = projectLocal(p).xy;
    lo = min(lo, m); hi = max(hi, m);
    if ((i & 4) != 0) { m = projectLocal(p - uSunV * k).xy; lo = min(lo, m); hi = max(hi, m); }
  }
  gl_Position = vec4(mapToClip(mix(lo, hi, aCorner)), 0.0, 1.0);
  vA = aA; vB = aB;
}`;

export const CAST_FS = `#version 300 es
precision highp float;
flat in vec4 vA;
flat in vec4 vB;
uniform highp sampler2D uDepth;
uniform vec3 uSunV;
uniform vec4 uMoving;
${CAM_GLSL}
${VIEW_GLSL}
${WORLD_GLSL}
out vec4 oColor;
void main() {
  float d01 = texelFetch(uDepth, ivec2(gl_FragCoord.xy), 0).r;
  if (d01 >= 1.0) discard;
  vec3 o = worldAt(gl_FragCoord.xy, d01) - vec3(vA.xy, vA.z + vB.z * 0.5);
  float c = cos(vA.w), s = sin(vA.w);
  vec3 ro = vec3(o.x * c + o.y * s, -o.x * s + o.y * c, o.z);
  vec3 rd = vec3(uSunV.x * c + uSunV.y * s, -uSunV.x * s + uSunV.y * c, uSunV.z);
  rd = mix(rd, vec3(1e-5), lessThan(abs(rd), vec3(1e-5)));
  vec3 h = vB.xyz * 0.5;
  vec3 t1 = (-h - ro) / rd, t2 = (h - ro) / rd;
  float tn = max(max(min(t1.x, t2.x), min(t1.y, t2.y)), min(t1.z, t2.z));
  float tf = min(min(max(t1.x, t2.x), max(t1.y, t2.y)), max(t1.z, t2.z));
  // (a point in the box or on it is the thing itself: what it shows of itself is lit by how it is turned)
  if (tf < tn || tn < 0.12) discard;
  if (vB.w > 0.5 && vB.w < 1.5) {
    bool hit = false;
    for (int i = 0; i < 8; i++) {
      vec3 q = ro + rd * mix(tn, tf, (float(i) + 0.5) / 8.0);
      if (length(q.xy) < h.x * (h.z - q.z) / (2.0 * h.z)) hit = true;
    }
    if (!hit) discard;
  }
  // What moves casts a lighter and a shorter shadow than what stands (the owner, 3 Dec 2026: "the shadows of cars
  // and other moving things are too much"): every car dragged a box's shadow as dark as a house's, 40 m long under
  // a low sun, across the street and up the walls. Its shadow is uMoving.x of a full one, reaches uMoving.y of its
  // own heights along the ground, and fades out over the last part of that.
  // A thing of rods and air (a big wheel, a crane's mast) lets most of the light through: uMoving.w of a shadow.
  float dark = 1.0;
  if (vB.w > 3.5) dark = 0.6;                         // a plane: seen on the ground, and no house's
  else if (vB.w > 2.5) dark = uMoving.w;
  else if (vB.w > 1.5) {
    float R = uMoving.y * vB.z;
    dark = uMoving.x * (1.0 - smoothstep(uMoving.z * R, R, tn * length(uSunV.xy)));
    if (dark <= 0.004) discard;
  }
  oColor = vec4(dark);
}`;

/**
 * Lamps that light what is round them (layer 10): a street lamp, a vehicle's headlamps and tail lamps, the blue
 * lamp of a vehicle on a call. Each is a rectangle of the screen over what its light can reach; a pixel in it is
 * lit by how far the surface it shows is from the lamp and how it is turned to it, in the surface's own colour
 * (added to the frame: a pool of light on the road is the road by day, as far as the lamp reaches). A headlamp
 * lights a cone ahead. No lamp casts a shadow: its light is short, and a wall turned away from it stays dark.
 */
export const LIGHTS_VS = `#version 300 es
in vec2 aCorner;
in vec4 aA;              // the lamp: local E, N, z; how far its light reaches (m)
in vec4 aB;              // a headlamp: the way it points (unit vector) and the cosine of its cone's half angle; a lamp that shines all round: w = -2
in vec4 aC;              // its light: r g b, strength
${CAM_GLSL}
${VIEW_GLSL}
flat out vec4 vA;
flat out vec4 vB;
flat out vec4 vC;
void main() {
  vec2 lo = vec2(1e9), hi = vec2(-1e9);
  if (aB.w < -1.5) {
    // a ball round the lamp: no wider on the map than its radius
    vec3 c = projectLocal(aA.xyz);
    float r = aA.w / uMpp;
    lo = c.xy - r; hi = c.xy + r;
  } else {
    // the box ahead of the lamp its cone fills: as long as the light reaches, as wide as the cone there, from
    // the road (1 m under the lamp) to 3 m over it
    vec3 f = normalize(vec3(aB.xy, 0.0)), s = vec3(-f.y, f.x, 0.0);
    float w = aA.w * sqrt(max(1.0 - aB.w * aB.w, 0.0)) / max(aB.w, 0.2) + 1.0;
    for (int i = 0; i < 8; i++) {
      vec3 p = aA.xyz + f * ((i & 1) == 0 ? -1.0 : aA.w) + s * ((i & 2) == 0 ? -w : w) + vec3(0.0, 0.0, (i & 4) == 0 ? -1.2 : 3.0);
      vec2 m = projectLocal(p).xy;
      lo = min(lo, m); hi = max(hi, m);
    }
  }
  gl_Position = vec4(mapToClip(mix(lo, hi, aCorner)), 0.0, 1.0);
  vA = aA; vB = aB; vC = aC;
}`;

export const LIGHTS_FS = `#version 300 es
precision highp float;
flat in vec4 vA;
flat in vec4 vB;
flat in vec4 vC;
uniform sampler2D uAlbedo;
uniform sampler2D uNormal;
uniform highp sampler2D uDepth;
uniform float uNight;     // how much of the lamps' light shows (0 by day)
uniform vec3 uBands;      // a cartoon's light: the number of steps a lamp's light falls off in, how much of it is stepped;
                          // and how much of the lamp's own colour shows on a dark surface
${CAM_GLSL}
${VIEW_GLSL}
${WORLD_GLSL}
${OCT_GLSL}
out vec4 oColor;
void main() {
  ivec2 fc = ivec2(gl_FragCoord.xy);
  float d01 = texelFetch(uDepth, fc, 0).r;
  if (d01 >= 1.0) discard;
  vec3 P = worldAt(gl_FragCoord.xy, d01);
  vec3 v = vA.xyz - P;
  float d = length(v);
  if (d >= vA.w) discard;
  vec3 l = v / max(d, 1e-4);
  float a = 1.0 - d / vA.w;
  a *= a;
  if (vB.w > -1.5) {
    float c = dot(-l, vB.xyz);
    a *= smoothstep(vB.w, mix(vB.w, 1.0, 0.4), c);
  }
  if (a <= 0.003) discard;
  a = mix(a, ceil(a * uBands.x) / uBands.x, uBands.y);
  vec3 n = octDecode(texelFetch(uNormal, fc, 0).rg);
  float facing = clamp((dot(n, l) + 0.25) / 1.25, 0.0, 1.0);
  vec3 alb = mix(texelFetch(uAlbedo, fc, 0).rgb, vec3(1.0), uBands.z);
  oColor = vec4(alb * vC.rgb * (vC.a * a * facing * uNight), 1.0);
}`;

/** An event's points of light (events.ts eventSparks): lights in trees, torches, a firework's sparks. A small
 * round glow where each is, as big on the screen as its size on the ground (two pixels at the least), laid over
 * the frame and hidden behind whatever is nearer. */
export const SPARK_VS = `#version 300 es
in vec2 aCorner;
in vec4 aA;              // local E, N, z; size (m)
in vec4 aB;              // r g b, strength
${CAM_GLSL}
${VIEW_GLSL}
uniform float uEps;
out vec2 vUV;
flat out vec4 vB;
void main() {
  vec3 m = projectLocal(aA.xyz);
  float r = max(aA.w / uMpp * uView.z, 2.0);
  gl_Position = vec4(mapToClip(m.xy) + (aCorner * 2.0 - 1.0) * r / uSize * 2.0, depth01(m.z - uEps) * 2.0 - 1.0, 1.0);
  vUV = aCorner * 2.0 - 1.0;
  vB = aB;
}`;

export const SPARK_FS = `#version 300 es
precision highp float;
in vec2 vUV;
flat in vec4 vB;
uniform float uNight;
out vec4 oColor;
void main() {
  float r = length(vUV);
  if (r > 1.0) discard;
  float a = smoothstep(1.0, 0.25, r) * 0.6 + smoothstep(0.45, 0.0, r) * 0.7;
  // a strength over 2 is a flame's or a firework's (less 2): it shows by day too, at 0.45; a lamp's only from dusk
  float k = vB.a > 1.5 ? (vB.a - 2.0) * max(uNight, 0.45) : vB.a * uNight;
  // laid over the frame, not added to it: a spark over the paper beyond the map (a firework's, in the sky) shows too
  oColor = vec4(vB.rgb, min(a * k, 1.0));
}`;

// ------------------------------------------------------------------------------------------------ look (layer 14)
/** Grade (a projection: channels clamped, saturation capped, so applying it twice changes nothing) and ink where the
 * geometry breaks (depth steps, creases), never from colour. */
export const LOOK_FS = `#version 300 es
precision highp float;
uniform sampler2D uLit;
uniform sampler2D uNormal;
uniform highp sampler2D uDepth;
uniform sampler2D uAlbedo;
${CAM_GLSL}
${OCT_GLSL}
uniform vec4 uLook;        // sat max, lum min, lum max, ink depth (m)
uniform ivec2 uInkPx;      // the outline's width (px): on the nearer side of a silhouette, and on the farther side
uniform float uInkMin;     // the depth step one screen pixel can hold on steep ground (m)
uniform float uInkCos;
uniform vec3 uInk;
uniform float uLookOn;
uniform float uLimbInk;    // a leafless tree's outline: this share of the limb's own colour (0: the ink's, as everything's)
uniform int uDebug;
uniform vec4 uFog;         // weather.ts: fog (0 to 1), how light the day is, thick below .z and thin above .w (m)
uniform vec2 uFogGrey;     // its grey by day and by night
${VIEW_GLSL}
${WORLD_GLSL}
out vec4 oColor;
// fog: a haze over everything, and thick where the ground is low (the Alzette's and the Pétrusse's valleys fill
// first). After the outline, which is in the fog too.
vec3 fogged(vec3 c, ivec2 p) {
  if (uFog.x <= 0.0) return c;
  float d01 = texelFetch(uDepth, p, 0).r;
  if (d01 >= 1.0) return c;
  float z = worldAt(gl_FragCoord.xy, d01).z;
  float f = uFog.x * (0.25 + 0.65 * (1.0 - smoothstep(uFog.z, uFog.w, z)));
  return mix(c, vec3(mix(uFogGrey.y, uFogGrey.x, uFog.y)) * vec3(0.97, 0.99, 1.02), clamp(f, 0.0, 0.85));
}
// a tree's trunk or limb: layer 7, and no crown
bool limbAt(ivec2 q) { int l = int(floor(texelFetch(uAlbedo, q, 0).a * 255.0 + 0.5)); int k = int(floor(texelFetch(uNormal, q, 0).b * 255.0 + 0.5)); return l == 7 && (k < 1 || k > 4); }
vec3 grade(vec3 c) {
  c = clamp(c, uLook.y, uLook.z);
  float mx = max(c.r, max(c.g, c.b)), mn = min(c.r, min(c.g, c.b));
  float s = (mx - mn) / max(mx, 1e-6);
  if (s > uLook.x + 1e-4) c = mx - (mx - c) * (uLook.x / s);
  return c;
}
float dAt(ivec2 p) {
  float d01 = texelFetch(uDepth, p, 0).r;
  return d01 >= 1.0 ? 1e9 : (uDepthRange.x + d01 * (uDepthRange.y - uDepthRange.x)) / 100.0;
}
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy);
  vec3 c = texelFetch(uLit, p, 0).rgb;
  if (uDebug != 0 || uLookOn < 0.5) { oColor = vec4(c, 1.0); return; }
  float d = dAt(p);
  bool ink = false;
  int lay = int(floor(texelFetch(uAlbedo, p, 0).a * 255.0 + 0.5));
  if (d < 1e8) {
    vec3 n = octDecode(texelFetch(uNormal, p, 0).rg);
    ivec2 nb[4] = ivec2[4](ivec2(1, 0), ivec2(-1, 0), ivec2(0, 1), ivec2(0, -1));
    for (int i = 0; i < 4; i++) {
      ivec2 q = p + nb[i];
      float dq = dAt(q);
      if (dq - d > max(uLook.w, uInkMin)) ink = true;                    // a silhouette: the line on the nearer side
      if (uInkPx.x > 1 && dAt(p + 2 * nb[i]) - d > max(uLook.w, uInkMin)) ink = true;       // ... two pixels of it
      // ... and one on the farther side; not behind a leafless tree's limb, whose line is its own (below)
      if (uInkPx.y > 0 && d - dq > max(uLook.w, uInkMin) && !(uLimbInk > 0.0 && limbAt(q))) ink = true;
      // a model (a vehicle, an event's object) has its outline whatever stands behind it: a car is lower than
      // the depth a silhouette asks for, and would have none
      if (lay >= 8 && dq >= d && int(floor(texelFetch(uAlbedo, q, 0).a * 255.0 + 0.5)) != lay) ink = true;
      if (i < 2 && (lay == 5 || lay == 6 || lay == 9) && dq < 1e8 && abs(dq - d) < uLook.w) {
        vec3 nq = octDecode(texelFetch(uNormal, q, 0).rg);
        if (dot(n, nq) < uInkCos) ink = true;            // a crease
      }
    }
  }
  // a lamp's glass and a festive bulb are light, not a thing with an outline: inked, a string of bulbs is a row of
  // black dots by day and by night
  if (lay >= 8 && d < 1e8) { int kq = int(floor(texelFetch(uNormal, p, 0).b * 255.0 + 0.5)); if (kq == 6 || kq == 7) ink = false; }
  // a leafless tree: a limb is thinner than two outlines, and inked in black a wood of bare trees is a thicket of
  // black sticks (the owner, 2 Dec 2026: "so ugly"). Its outline is a darker tone of its own bark.
  if (uLimbInk > 0.0 && d < 1e8 && limbAt(p)) { oColor = vec4(fogged(grade(ink ? c * uLimbInk : c), p), 1.0); return; }
  oColor = vec4(fogged(ink ? grade(uInk) : grade(c), p), 1.0);
}`;

// ------------------------------------------------------------------------------------------------ tunnel view
function swap(src: string, from: string, to: string): string {
  if (!src.includes(from)) throw new Error("shader text not found: " + from);
  return src.replace(from, to);
}

/** The look pass of the tunnel view (rule 3): the same pass, then the city at a fixed opacity over a neutral ground
 * colour (uFade: colour, opacity). The view off uses LOOK_FS itself, untouched. */
export const LOOK_FADE_FS = swap(swap(swap(LOOK_FS,
  "out vec4 oColor;", "uniform vec4 uFade;\nout vec4 oColor;"),
  "if (uDebug != 0 || uLookOn < 0.5) { oColor = vec4(c, 1.0); return; }",
  "if (uDebug != 0) { oColor = vec4(c, 1.0); return; }\n  if (uLookOn < 0.5) { oColor = vec4(mix(uFade.rgb, c, uFade.a), 1.0); return; }"),
  "oColor = vec4(fogged(ink ? grade(uInk) : grade(c), p), 1.0);", "oColor = vec4(mix(uFade.rgb, ink ? grade(uInk) : grade(c), uFade.a), 1.0);");

// (v2/docs/specs/tunnel-view.md) The tubes of tunnels.json, drawn after the look pass over the faded city: unlit,
// one fill per family, darker by one step per 10 m under the surface, ink on the edges of the floor and the top of
// the far wall, the centre line on the floor. Their own depth buffer (uDepthRange is the tubes' range here).
export const TUN_VS = `#version 300 es
in vec3 aPos;            // local E, N, z
in vec4 aAttr;           // a, b (across a face: its inked edges are at |a| = 1; src/tunnels.ts), cover (m), face + 4 * family
in float aIdx;           // tube index
in vec3 aSegA;           // a floor's segment of the centre line: its two ends (local E, N, z)
in vec3 aSegB;
${CAM_GLSL}
${VIEW_GLSL}
out vec2 vAB;
out float vCover;
flat out float vCode;
flat out float vIdx;
flat out vec4 vSeg;      // that segment on screen (device px from the top left)
void main() {
  vec3 m = projectLocal(aPos);
  gl_Position = vec4(mapToClip(m.xy), depth01(m.z) * 2.0 - 1.0, 1.0);
  vSeg = vec4((projectLocal(aSegA).xy - uView.xy) * uView.z + uSize * 0.5, (projectLocal(aSegB).xy - uView.xy) * uView.z + uSize * 0.5);
  vAB = aAttr.xy;
  vCover = aAttr.z;
  vCode = aAttr.w;
  vIdx = aIdx;
}`;

/** uDebug 6 (?debug=xid): red = class (1 floor, 2 wall, 3 end, 4 centre line; 5 vehicle: XVEH_FS) + 16 * depth
 * step, green and blue = the tube index; 7 (?debug=xdepth): the depth buffer's 24 bits. The checks read these
 * (scripts/xray_checks.mjs). */
export const TUN_FS = `#version 300 es
precision highp float;
precision highp int;
in vec2 vAB;
in float vCover;
flat in float vCode;
flat in float vIdx;
flat in vec4 vSeg;
uniform vec2 uSize;
uniform vec3 uFloor[2];    // per family: the graph's tunnels, the casemates
uniform vec3 uWall[2];
uniform vec3 uDeep;
uniform vec3 uAxis;
uniform vec3 uInk;
uniform vec3 uTone;        // metres per depth step, steps at most, how far towards uDeep the last step goes
uniform vec3 uLine;        // widths (screen px): ink, the centre line, the narrowest tunnel that gets a centre line
uniform int uDebug;
out vec4 oColor;
vec3 code24(float v) {
  float r = mod(v, 256.0), g = mod(floor(v / 256.0), 256.0), b = floor(v / 65536.0);
  return vec3(r, g, b) / 255.0;
}
void main() {
  int code = int(vCode + 0.5);
  int face = code - 4 * (code / 4);
  int fam = code / 4;
  float steps = min(floor(max(vCover, 0.0) / uTone.x), uTone.y);
  float wa = fwidth(vAB.x), wb = fwidth(vAB.y);
  // the ink never takes more than a third of a face, so a tube a few pixels wide keeps its colour
  float ia = min(uLine.x * wa, 0.33), ib = min(uLine.x * wb, 0.33);
  bool ink = false, axis = false;
  if (face == 0) {
    ink = 1.0 - abs(vAB.x) < ia && vAB.y > 0.0;       // the floor's edge, where its wall stands
    // the centre line: this pixel's distance to the profile's segment on screen
    vec2 f = vec2(gl_FragCoord.x, uSize.y - gl_FragCoord.y), d = vSeg.zw - vSeg.xy;
    float t = clamp(dot(f - vSeg.xy, d) / max(dot(d, d), 1e-9), 0.0, 1.0);
    axis = distance(f, vSeg.xy + d * t) <= 0.5 * uLine.y;
  } else if (face == 1) {
    ink = 1.0 - vAB.x < ia;
  } else {
    ink = 1.0 - abs(vAB.x) < ia || 1.0 - vAB.y < ib;
  }
  if (uDebug == 6) {
    float cls = axis ? 4.0 : float(face) + 1.0;
    float idx = floor(vIdx + 0.5);
    oColor = vec4((cls + 16.0 * steps) / 255.0, mod(idx, 256.0) / 255.0, floor(idx / 256.0) / 255.0, 1.0);
    return;
  }
  if (uDebug == 7) { oColor = vec4(code24(floor(gl_FragCoord.z * 16777215.0 + 0.5)), 1.0); return; }
  vec3 c = face == 0 ? uFloor[fam] : uWall[fam];
  c = mix(c, uDeep, uTone.z * steps / max(uTone.y, 1.0));
  if (axis && fam == 0 && 2.0 / max(wa, 1e-6) >= uLine.z) c = uAxis;     // on a tunnel wide enough on screen
  if (ink) c = uInk;
  oColor = vec4(c, 1.0);
}`;

/** A vehicle in a tunnel (rule 4): its own colour, no light; with VEH_VS, against the tubes' depth. */
export const XVEH_FS = `#version 300 es
precision highp float;
precision highp int;
in vec3 vN;
flat in float vCol;
uniform vec3 uColours[8];
uniform float uSide;       // the tone of its sides (its roof is 1)
uniform int uDebug;
out vec4 oColor;
void main() {
  if (uDebug == 6) { oColor = vec4(5.0 / 255.0, 0.0, 0.0, 1.0); return; }
  if (uDebug == 7) {
    float v = floor(gl_FragCoord.z * 16777215.0 + 0.5);
    oColor = vec4(mod(v, 256.0) / 255.0, mod(floor(v / 256.0), 256.0) / 255.0, floor(v / 65536.0) / 255.0, 1.0);
    return;
  }
  vec3 c = uColours[int(vCol + 0.5)];
  oColor = vec4(vN.z > 0.5 ? c * 0.92 + 0.08 : c * uSide, 1.0);
}`;


// ------------------------------------------------------------------------------------------------ weather (layer 11)
/** What falls (weather.ts): rain in thin streaks, slanting with the wind, or snow in flakes that sway as they fall,
 * over the finished frame, in the screen's own pixels (the art's pixels: a streak is one wide). Three depths of
 * them, the nearer bigger and faster. A storm's flash lights the whole frame for a moment. With ?nosim it stands. */
export const PRECIP_FS = `#version 300 es
precision highp float;
uniform vec4 uPrecip;      // rain (0 to 1), snow (0 to 1), the clock (s), the art's pixel (screen px)
uniform vec4 uWindS;       // the wind across the screen (screen px a second, x), the night's dimming, the flash, 0
out vec4 oColor;
float h21(vec2 p) { p = fract(p * vec2(233.34, 851.73)); p += dot(p, p + 23.45); return fract(p.x * p.y); }
float streak(vec2 q, float t, float cw, float ch, float sp, float slant, float dens, float seed) {
  q.x += q.y * slant;
  float col = floor(q.x / cw);
  float y = q.y + t * sp + h21(vec2(col, seed)) * ch * 9.0;
  float row = floor(y / ch);
  float r = h21(vec2(col, row + seed * 17.0));
  if (r > dens) return 0.0;
  float fy = fract(y / ch), dx = (fract(q.x / cw) - 0.5 - (r / dens - 0.5) * 0.7) * cw;
  float len = 0.22 + 0.2 * r;
  return step(fy, len) * step(abs(dx), 0.5) * (0.5 + 0.5 * fy / len);
}
float flake(vec2 q, float t, float cs, float sp, float dens, float seed, float px) {
  vec2 g = q / cs; g.y += t * sp / cs;
  vec2 cell = floor(g);
  float r = h21(cell + seed);
  if (r > dens) return 0.0;
  vec2 at = vec2(0.2 + 0.6 * h21(cell + seed + 3.1), 0.2 + 0.6 * h21(cell + seed + 7.7));
  at.x += 0.18 * sin(t * (0.8 + r) + r * 40.0);
  vec2 d = (fract(g) - at) * cs;
  return step(max(abs(d.x), abs(d.y)), px);
}
void main() {
  vec2 q = floor(gl_FragCoord.xy / uPrecip.w);       // the art's pixels
  float t = uPrecip.z, a = 0.0;
  vec3 col = vec3(0.0);
  if (uPrecip.x > 0.0) {
    float slant = clamp(-uWindS.x / 900.0, -0.35, 0.35);
    float r = streak(q, t, 7.0, 46.0, 520.0, slant, 0.22 * uPrecip.x, 1.0)
            + 0.7 * streak(q + 31.0, t, 5.0, 30.0, 380.0, slant, 0.28 * uPrecip.x, 2.0)
            + 0.45 * streak(q + 77.0, t, 4.0, 20.0, 260.0, slant, 0.34 * uPrecip.x, 3.0);
    a = clamp(r, 0.0, 1.0) * (0.3 + 0.25 * uPrecip.x);
    col = vec3(0.8, 0.85, 0.94);
  }
  if (uPrecip.y > 0.0) {
    vec2 w = vec2(uWindS.x * t * 0.25, 0.0);
    float f = flake(q + w, t, 26.0, 34.0, 0.5 * uPrecip.y, 1.0, 1.0)
            + flake(q + w * 0.7 + 13.0, t, 17.0, 22.0, 0.55 * uPrecip.y, 2.0, 0.5)
            + flake(q + w * 0.5 + 41.0, t, 11.0, 14.0, 0.6 * uPrecip.y, 3.0, 0.5);
    float sa = clamp(f, 0.0, 1.0) * 0.9;
    col = mix(col, vec3(0.98, 0.99, 1.0), sa / max(a + sa, 1e-3));
    a = max(a, sa);
  }
  col *= uWindS.y;
  // a flash lights everything: white over the frame
  a = max(a, uWindS.z * 0.55);
  col = mix(col, vec3(0.95, 0.96, 1.0), uWindS.z > 0.0 ? uWindS.z : 0.0);
  if (a <= 0.003) discard;
  oColor = vec4(col, a);
}`;
