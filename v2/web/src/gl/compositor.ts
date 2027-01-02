// The layer compositor (v2/docs/specs/compositor.md): one WebGL2 canvas.
//
//  1. G-pass: for the visible tiles, every layer that is on draws its colour, normal and class at its own depth
//     (gl_FragDepth from its depth tile) into a G-buffer, so the nearest surface wins per pixel (ties: later layer).
//     Layers 1 and 2 share a pass (the relief multiplies the ground). Vehicles (layer 12) are 3D boxes at their
//     profile height, depth-tested against the same buffer, per pixel.
//  2. Shadow pass (layer 9), before the vehicles are drawn: the cast shadow of every pixel, marched through the
//     shadow height map for the sun's real position (the moon's at night). A shadow belongs to a place and a light,
//     not to a frame, so a pixel that showed the same surface in the last frame keeps its value and only the others
//     are marched (compositor.md "Shadows are kept").
//     Light pass (layers 9 and 11): sun shading from the normal, the kept shadows, the sky grade, seasons and snow.
//  3. Night (layer 10): lit windows and street lamps, depth-tested against the G-buffer, added on.
//  4. Look (layer 14): grade and ink from the geometry, to the canvas.
//  5. Tunnel view (?xray, tunnel-view.md), only while it is on: the look pass fades the city over a neutral ground,
//     then the tunnels' tubes are drawn unlit with their own depth, and the vehicles inside them against that depth.
//  Landmark cutaways (?cutaway, landmark-cutaways.md), only while one is on: layer 5 is drawn without the pixels of
//     the buildings the cutaway replaces (by id), then the cutaway's own tiles as layer 5, at their own depth; so the
//     night, the look, the vehicles and the tunnel view treat the cut building as any building. The light does too,
//     but for the opening itself (the cut and the inside faces), which gets the sky's light only (LIGHT_CUT_FS;
//     ?off=cutlight lights it as any building, for the checks).
// Any layer can be switched off (?off=...): it is then neither drawn nor casting shadows.

import type { LightConfig, ReleaseIndex } from "../data.ts";
import type { Weather } from "../weather.ts";
import { fetchBin, fetchImage, levelScale } from "../data.ts";
import { rankOf, retryWaitMs, Stale, type Rank } from "../loadq.ts";
import { BLUR_FS, FOCUS, FOCUS_FS, FOCUS_VS, focusAt, INKS, dayShare, STYLE_LIGHT_CUT_FS, STYLE_LIGHT_FS, STYLE_LOOK_FS, STYLE_POST_FS, WINMASK_FS, WINMASK_VS } from "./style.ts";
import { grade, litShare, nightFactor } from "./grade.ts";
import { duskFactor, streetLamps, vehicleLights } from "../lights.ts";
import { coarseTops, TOP_CELLS, type Tops } from "../heightmap.ts";
import { CAST_FS, CAST_VS, CUT_LAYER_FS, FULL_VS, GROUND_FS, SPARK_FS, SPARK_VS, LAMP_FS, LAMP_VS, LAYER_FS, LIGHT_CUT_FS, LIGHT_FS, LIGHTS_FS, LIGHTS_VS, LOOK_FADE_FS, LOOK_FS, MODEL_FS, PRECIP_FS, MODEL_VS, SHADOW_FS, TILE_VS, TUN_FS, TUN_VS, VEH_FS,
  VEH_VS, WIN_CUT_VS, WIN_FS, WIN_VS, XVEH_FS } from "./shaders.ts";
import { sliceHalfPlanes, tileMeets, type CutLandmark } from "../cutaways.ts";
import { tubeMesh, VERTEX_FLOATS, type TunnelsData } from "../tunnels.ts";
import { headingCS, project, tiltSC, turnIn } from "../heading.ts";
import { groundBox } from "../three/camera.ts";

export const LAYER_ID: Record<string, number> = { ground: 1, relief: 2, water: 3, transport: 4, buildings: 5, structures: 6, trees: 7 };
const DRAW_ORDER = ["water", "transport", "buildings", "structures", "trees"];
const STALE_FRAMES = 8;      // a waiting tile no frame has asked for in this many frames is not loaded
const STAND_IN = 3;          // while a tile loads, the tile this many zooms coarser is asked for too and drawn in its place
const TILES_MB = 384;        // the tiles' textures kept beyond those the frame uses (a tile of the merged set is 2.25 MB)
const UPLOAD_MS = 4;
const TEX_POOL = 96;          // textures of a kind kept for the next tiles         // the GPU uploads of tiles a frame may take (at least two tiles a frame)
const REST_MS = 150;         // a view that has not changed for this long is at rest (the kept shadows are then made exact)

export interface View { cx: number; cy: number; scale: number }
export interface LightState {
  sun: [number, number, number]; el: number; az: number;
  season: string; snow: boolean; hour: number; debug: number; off: Set<string>;
  xray?: boolean;          // tunnel view on
  bare?: boolean;          // the broadleaved trees have no leaves (mid November to the end of March)
  water?: number;          // the moving water's clock (s); undefined or with ?off=flow: the water stands as the art has it
  day?: number;            // the day of the year, for the fields (crops.ts)
  terraces?: boolean;      // do cafés' tables stand outside (params.ts terraceSeason); undefined: they do
  clock?: number;          // the clock of what turns and twinkles (s): a ride's turning parts, a festive bulb; undefined: they stand
  cut?: string[];          // the landmarks whose cutaway is on
  weather?: Weather | null;   // weather.ts: none is a clear day
  weatherClock?: number;   // what falls goes by this clock (s); undefined: it stands
}
/** deep: per vehicle, 1 when it is in a tunnel past its portal (tunnel view draws those in their tube). */
export interface VehicleInstances { count: number; inst: Float32Array; size: Float32Array; deep?: Uint8Array;
  /** per vehicle, the rise of its way along its heading (m per m): it lies along its way (none: level) */
  tilt?: Float32Array;
  /** per vehicle, its lamps: 1 headlamps at its front, 2 tail lamps at its rear, 4 a blue lamp flashing */
  lamps?: Uint8Array;
  /** per vehicle, its model (an index into the release's models) and its own colour (r g b, scale) */
  model?: Uint8Array; tint?: Float32Array;
  /** more shadows of things that move (the planes': planes/fly.ts), eight floats each as CAST_VS takes them; a vehicle of no size casts none itself */
  casts?: Float32Array }
/** A run of instances of one model in an instance buffer (eight floats each: E, N, z, heading; r, g, b, scale). */
export type ModelRun = [model: number, first: number, count: number];
/** A model's turning part (v2/layers/models.py, "What turns"): about `axis` through `pivot`, rad_s radians a second;
 * with an anchor, the part is carried round level by it. */
export interface ModelTurn { pivot: number[]; axis: number[]; rad_s: number; anchor: number[] | null; wave?: number[] }
/** In the art style some windows stay dark: that share of the plain night's lit homes is lit. */
const STYLE_LIT = 0.82;
export const DEBUG_XID = 6, DEBUG_XDEPTH = 7;
const VEH_COLOURS = new Float32Array([[0.78, 0.22, 0.2], [0.2, 0.36, 0.62], [0.92, 0.9, 0.86], [0.22, 0.24, 0.26], [0.85, 0.72, 0.25],
  [0.82, 0.16, 0.18], [0.86, 0.86, 0.84], [0.35, 0.55, 0.3]].flat());

interface TileTex { c?: WebGLTexture; g?: WebGLTexture; k?: WebGLTexture; dmin: number; ready: boolean; failed?: boolean; used: number }
const CUT_MAX = 8, CUT_IDS = 16;      // landmarks and replaced buildings at once (the shaders' array sizes)
export interface Cut { key: string; lm: CutLandmark }

export function compile(gl: WebGL2RenderingContext, vs: string, fs: string): WebGLProgram {
  const mk = (type: number, src: string) => {
    const s = gl.createShader(type)!;
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) + "\n" + src.split("\n").map((l, i) => `${i + 1}: ${l}`).join("\n"));
    return s;
  };
  const p = gl.createProgram()!;
  gl.attachShader(p, mk(gl.VERTEX_SHADER, vs));
  gl.attachShader(p, mk(gl.FRAGMENT_SHADER, fs));
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p) ?? "link");
  return p;
}

export class Prog {
  loc = new Map<string, WebGLUniformLocation | null>();
  constructor(public gl: WebGL2RenderingContext, public p: WebGLProgram) {}
  u(name: string) {
    if (!this.loc.has(name)) this.loc.set(name, this.gl.getUniformLocation(this.p, name));
    return this.loc.get(name)!;
  }
  f(name: string, ...v: number[]) {
    const gl = this.gl, l = this.u(name);
    if (l === null) return;
    if (v.length === 1) gl.uniform1f(l, v[0]); else if (v.length === 2) gl.uniform2f(l, v[0], v[1]);
    else if (v.length === 3) gl.uniform3f(l, v[0], v[1], v[2]); else gl.uniform4f(l, v[0], v[1], v[2], v[3]);
  }
  i(name: string, ...v: number[]) {
    const gl = this.gl, l = this.u(name);
    if (l === null) return;
    if (v.length === 1) gl.uniform1i(l, v[0]); else gl.uniform2i(l, v[0], v[1]);
  }
}

/** The direction a cast shadow is marched towards: the light's, raised to `minEl` degrees above the horizon if it is
 * lower (light.json march.min_cast_el_deg; its direction along the ground kept). */
/** How far a crown's edge sways in a strong wind (m): the light pass moves a tree's pixels by this, at most
 * WIND_SWAY_MAX_PX screen pixels. (One pixel at most could not be seen; the owner asked where it was, 5 Dec 2026.) */
export const WIND_SWAY_M = 0.9;
export const WIND_SWAY_MAX_PX = 3;

export function castDir(d: readonly number[], minEl: number): [number, number, number] {
  const h = Math.hypot(d[0], d[1]);
  const el = Math.atan2(d[2], h) * 180 / Math.PI;
  if (!(minEl > 0) || el >= minEl || h === 0 || d[2] <= 0) return [d[0], d[1], d[2]];
  const r = minEl * Math.PI / 180;
  return [d[0] / h * Math.cos(r), d[1] / h * Math.cos(r), Math.sin(r)];
}

export class Compositor {
  gl: WebGL2RenderingContext;
  W = 1; H = 1;
  protected quad: WebGLBuffer;
  protected progLayer: Prog; protected progGround: Prog; protected progVeh: Prog; protected progLight: Prog;
  protected progPrecip: Prog;
  /** The art style (style.ts): its light, the windows' mask, its lines, its blur and its print. */
  protected sty: { light: Prog; mask: Prog; look: Prog; blur: Prog; post: Prog };
  protected stybuf: { fb: WebGLFramebuffer; color: WebGLTexture; maskFb: WebGLFramebuffer; mask: WebGLTexture;
    small: { fb: WebGLFramebuffer; tex: WebGLTexture }[]; w: number; h: number; half: { fb: WebGLFramebuffer; tex: WebGLTexture; w: number; h: number } | null } | null = null;
  /** The soft focus in place of the style's lens (the three.js viewer, where the device is strong enough): what lies nearer or further than what is looked at is soft. */
  softFocus = false;
  protected progFocus: Prog | null = null;
  protected progWin: Prog; protected progLamp: Prog; protected progLook: Prog; protected progLights: Prog; protected progCast: Prog;
  /** The shadows of the vehicles and of an event's objects this frame (CAST_FS): a mask the size of the frame; the
   * boxes that cast them (eight floats each); the models' sizes and kinds (a fir casts a cone's shadow). */
  protected dyn: { fb: WebGLFramebuffer; tex: WebGLTexture } | null = null;
  protected castBuf: WebGLBuffer | null = null; protected castData = new Float32Array(8 * 1024);
  /** The events' points of light this frame (events.ts eventSparks: eight floats each). */
  protected progSpark!: Prog; protected sparkBuf: WebGLBuffer | null = null; protected sparks: { data: Float32Array; n: number } | null = null;
  setSparks(data: Float32Array | null, n = 0) { this.sparks = data && n ? { data, n } : null; }
  /** The street lamps (lights.ts), and as things: their models' instances. */
  protected lamps: (ReturnType<typeof streetLamps> & { kinds: string[] }) | null = null;
  protected lampThings: { buf: WebGLBuffer; runs: ModelRun[]; key: string; all: Float32Array; of: ModelRun[]; ids: Int32Array } | null = null;
  /** The lamps in and round the view (nearLamps): which, their posts as CAST_FS takes them, and the box they were taken for. */
  protected lampsNear: { ids: number[]; cast: Float32Array; box: number[]; cam: string } | null = null;
  protected modelSize: number[][] = []; protected modelKind: string[] = [];
  /** The lamps that light what is round them: the street lamps (kept), then this frame's vehicles' (LIGHTS_VS). */
  protected lightBuf: WebGLBuffer | null = null; protected lightData = new Float32Array(12 * 1024); protected lampPts: Float32Array | null = null;
  protected progModel: Prog;
  // the models' mesh (v2/layers/models.py: ten floats a vertex) and where each model's vertices are in it
  protected mesh: { buf: WebGLBuffer; first: number[]; count: number[] } | null = null;
  protected modelInst: WebGLBuffer;
  protected modelScratch = new Float32Array(8 * 4096);
  // the vehicles' rise along their heading, an instance's one float, in the order they are drawn in
  protected tiltBuf: WebGLBuffer; protected tiltScratch = new Float32Array(4096);
  // an event's objects (layer 13): they stand still, so their instances are uploaded once
  protected objects: { buf: WebGLBuffer; runs: ModelRun[]; key: string; inst: Float32Array } | null = null;
  protected modelTurns: ({ P: Float32Array; A: Float32Array; Q: Float32Array } | null)[] = [];
  protected clock = 0;       // what turns and twinkles: its seconds (LightState.clock)
  protected modelCone: boolean[] = [];       // a model that tapers to a point casts a cone's shadow
  protected modelCast: (number[][] | null)[] = [];   // a model of several things apart: each thing's own shadow
  protected gbuf!: { fb: WebGLFramebuffer; albedo: WebGLTexture; normal: WebGLTexture; depth: WebGLTexture };
  protected litbuf!: { fb: WebGLFramebuffer; fbDepth: WebGLFramebuffer; color: WebGLTexture };
  // the kept shadows: two targets (one is read while the other is written), which holds the last frame's, the view
  // and the light they were made for, and whether every value in it is the march's own (not one read from near by)
  protected progShadow: Prog | null = null;
  protected sh: { fb: WebGLFramebuffer[]; depth: WebGLTexture[]; cast: WebGLTexture[]; cur: number; view: View | null; key: string;
    exact: boolean; moved: number } | null = null;
  /** Off: every pixel's shadow is marched every frame (the checks compare the two). */
  keepShadows = true;
  /** The kept shadows are near but not exact (the view is changing scale): a frame is owed once the view rests. */
  settling = false;
  protected tiles = new Map<string, TileTex>();
  protected frameNo = 0;
  protected hmA: WebGLTexture | null = null; protected hmB: WebGLTexture | null = null;
  protected hmTop: WebGLTexture | null = null;
  protected cube: { buf: WebGLBuffer; n: number }; protected vehBuf: WebGLBuffer; protected vehSize: WebGLBuffer;
  protected winBuf: WebGLBuffer | null = null; protected winCount = 0;
  protected lampBuf: WebGLBuffer | null = null; protected lampCount = 0;
  // tunnel view: its programs and target exist once enableXray() has run, its mesh once setTunnels() has
  protected xr: { look: Prog; tun: Prog; veh: Prog; inst: WebGLBuffer; size: WebGLBuffer } | null = null;
  protected xbuf: { fb: WebGLFramebuffer; color: WebGLTexture; depth: WebGLTexture } | null = null;
  protected tun: { buf: WebGLBuffer; vertices: number; graphVertices: number; range: [number, number] } | null = null;
  protected xInst = new Float32Array(4 * 4096); protected xSize = new Float32Array(4 * 4096);
  // cutaways: their programs exist once enableCutaways() has run; layer 5's id tiles are loaded only under a cutaway
  protected cutProg: { layer: Prog; win: Prog; light: Prog; style: Prog } | null = null;
  protected idTiles = new Map<string, { tex?: WebGLTexture; ready: boolean; used: number }>();
  pending = 0;
  protected failures = new Map<string, number>();     // tile key -> loads the network failed in a row
  onTile: () => void = () => {};
  /** Tiles loaded and waiting to go to the GPU: a few each frame, the coarse first (all at once, many tiles
   * arriving together stopped a frame for up to 80 ms while panning). */
  protected uploads: { rank: Rank; run: () => void; /** ms it takes later in the picture */ later?: number }[] = [];
  /** Tiles still to go to the GPU (a frame is owed while there are). */
  get uploading() { return this.uploads.length; }
  protected uploadMs = UPLOAD_MS;
  protected upload() {
    if (!this.uploads.length) return;
    this.uploads.sort((a, b) => rankOf(b.rank) - rankOf(a.rank));
    const s = performance.now();
    let n = 0, later = 0;
    while (this.uploads.length && (n < 2 || performance.now() - s + later < this.uploadMs)) {
      const u0 = performance.now();
      const u = this.uploads.shift()!;
      u.run(); n++; later += u.later ?? 0;
      this.stats.uploadMax = Math.max(this.stats.uploadMax, performance.now() - u0);
    }
    if (this.uploads.length) this.onTile();
  }
  stats = { tilesDrawn: 0, tilesMissing: 0, tunnelVehicles: 0, shadowKeep: 0, tilesMB: 0, uploadMax: 0 };

  constructor(public canvas: HTMLCanvasElement, public idx: ReleaseIndex) {
    const gl = canvas.getContext("webgl2", { antialias: false, depth: false, alpha: false, preserveDrawingBuffer: true,
      powerPreference: "high-performance" });
    if (!gl) throw new Error("WebGL2 is not available");
    this.gl = gl;
    gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    this.quad = gl.createBuffer()!;
    gl.bindBuffer(gl.ARRAY_BUFFER, this.quad);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), gl.STATIC_DRAW);
    this.progLayer = this.make(TILE_VS, LAYER_FS);
    this.progGround = this.make(TILE_VS, GROUND_FS);
    this.progVeh = this.make(VEH_VS, VEH_FS);
    this.progModel = this.make(MODEL_VS, MODEL_FS);
    this.modelInst = gl.createBuffer()!;
    this.tiltBuf = gl.createBuffer()!;
    this.progLight = this.make(FULL_VS, LIGHT_FS);
    // the shadow pass writes floats (a distance and a depth): without the extension the light pass marches itself
    if (gl.getExtension("EXT_color_buffer_float")) this.progShadow = this.make(FULL_VS, SHADOW_FS);
    this.progWin = this.make(WIN_VS, WIN_FS);
    this.progLamp = this.make(LAMP_VS, LAMP_FS);
    this.progLights = this.make(LIGHTS_VS, LIGHTS_FS);
    this.progCast = this.make(CAST_VS, CAST_FS);
    this.progSpark = this.make(SPARK_VS, SPARK_FS);
    this.progLook = this.make(FULL_VS, LOOK_FS);
    this.progPrecip = this.make(FULL_VS, PRECIP_FS);
    this.sty = { light: this.make(FULL_VS, STYLE_LIGHT_FS), mask: this.make(WINMASK_VS, WINMASK_FS),
      look: this.make(FULL_VS, STYLE_LOOK_FS), blur: this.make(FULL_VS, BLUR_FS),
      post: this.make(FULL_VS, STYLE_POST_FS) };
    this.cube = this.makeCube();
    this.vehBuf = gl.createBuffer()!;
    this.vehSize = gl.createBuffer()!;
  }

  get cfg(): LightConfig { return this.idx.config; }

  /** A program of two of the shaders' texts, as this compositor's camera wants them (source). */
  protected make(vs: string, fs: string): Prog { return new Prog(this.gl, compile(this.gl, this.source(vs), this.source(fs))); }
  protected source(text: string): string { return text; }
  /** Whether the release has the leafless trees. */
  protected hasBare(): boolean { return !!this.idx.layers.trees_bare && !!this.idx.layers.far_bare; }
  /** Whether the camera has turned since the shadows kept were made, what it was then (for the shader), and how near
   *  (a share of the depths' range) two depths of one place are: the tiles' camera never turns, and theirs are equal. */
  protected turned(): boolean { return false; }
  protected setTurned(_p: Prog) { /* the three.js viewer's */ }
  protected sameDepth(): number { return 0; }
  /** The depth step a screen pixel of steep ground can hold (m). */
  protected pixelStep(view: View): number { return 4 * this.idx.camera.mpp / view.scale; }

  protected makeCube() {
    const gl = this.gl;
    const F: [number[], number[][]][] = [
      [[0, 0, 1], [[-.5, -.5, 1], [.5, -.5, 1], [.5, .5, 1], [-.5, .5, 1]]],
      [[1, 0, 0], [[.5, -.5, 0], [.5, .5, 0], [.5, .5, 1], [.5, -.5, 1]]],
      [[-1, 0, 0], [[-.5, .5, 0], [-.5, -.5, 0], [-.5, -.5, 1], [-.5, .5, 1]]],
      [[0, 1, 0], [[.5, .5, 0], [-.5, .5, 0], [-.5, .5, 1], [.5, .5, 1]]],
      [[0, -1, 0], [[-.5, -.5, 0], [.5, -.5, 0], [.5, -.5, 1], [-.5, -.5, 1]]],
    ];
    const v: number[] = [];
    for (const [n, q] of F) for (const i of [0, 1, 2, 0, 2, 3]) v.push(...q[i], ...n);
    const buf = gl.createBuffer()!;
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(v), gl.STATIC_DRAW);
    return { buf, n: v.length / 6 };
  }

  resize(w: number, h: number) {
    const gl = this.gl;
    if (w === this.W && h === this.H && this.gbuf) return;
    this.W = w; this.H = h;
    this.canvas.width = w; this.canvas.height = h;
    const tex = (internal: number, format: number, type: number) => {
      const t = gl.createTexture()!;
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texImage2D(gl.TEXTURE_2D, 0, internal, w, h, 0, format, type, null);
      for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      return t;
    };
    if (this.gbuf) {
      gl.deleteTexture(this.gbuf.albedo); gl.deleteTexture(this.gbuf.normal); gl.deleteTexture(this.gbuf.depth);
      gl.deleteFramebuffer(this.gbuf.fb); gl.deleteTexture(this.litbuf.color); gl.deleteFramebuffer(this.litbuf.fb);
      gl.deleteFramebuffer(this.litbuf.fbDepth);
    }
    if (this.sh) {
      [...this.sh.depth, ...this.sh.cast].forEach((x) => gl.deleteTexture(x)); this.sh.fb.forEach((x) => gl.deleteFramebuffer(x));
      this.sh = null;
    }
    const albedo = tex(gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE);
    const normal = tex(gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE);
    const depth = tex(gl.DEPTH_COMPONENT24, gl.DEPTH_COMPONENT, gl.UNSIGNED_INT);
    const fb = gl.createFramebuffer()!;
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, albedo, 0);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT1, gl.TEXTURE_2D, normal, 0);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, depth, 0);
    this.gbuf = { fb, albedo, normal, depth };
    const color = tex(gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE);
    // the light pass samples the depth, so its target has no depth attachment; the night pass tests against it
    const lfb = gl.createFramebuffer()!;
    gl.bindFramebuffer(gl.FRAMEBUFFER, lfb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, color, 0);
    const dfb = gl.createFramebuffer()!;
    gl.bindFramebuffer(gl.FRAMEBUFFER, dfb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, color, 0);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, depth, 0);
    this.litbuf = { fb: lfb, fbDepth: dfb, color };
    if (this.dyn) { gl.deleteTexture(this.dyn.tex); gl.deleteFramebuffer(this.dyn.fb); }
    const dtex = tex(gl.R8, gl.RED, gl.UNSIGNED_BYTE), yfb = gl.createFramebuffer()!;
    gl.bindFramebuffer(gl.FRAMEBUFFER, yfb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, dtex, 0);
    this.dyn = { fb: yfb, tex: dtex };
    {
      const old = this.stybuf;
      if (old) {
        for (const t of [old.color, old.mask, ...old.small.map((x) => x.tex), ...(old.half ? [old.half.tex] : [])]) gl.deleteTexture(t);
        for (const f of [old.fb, old.maskFb, ...old.small.map((x) => x.fb), ...(old.half ? [old.half.fb] : [])]) gl.deleteFramebuffer(f);
      }
      const target = (t: WebGLTexture, z: WebGLTexture | null = null) => {
        const f = gl.createFramebuffer()!;
        gl.bindFramebuffer(gl.FRAMEBUFFER, f);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
        if (z) gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, z, 0);
        return f;
      };
      const soft = (t: WebGLTexture) => {
        gl.bindTexture(gl.TEXTURE_2D, t);
        for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.LINEAR);
        return t;
      };
      const c = soft(tex(gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE)), m = tex(gl.R8, gl.RED, gl.UNSIGNED_BYTE);
      const sw = Math.max(1, w >> 2), sh = Math.max(1, h >> 2);
      const small = [0, 1].map(() => {
        const t = soft(tex(gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE));
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, sw, sh, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
        return { fb: target(t), tex: t };
      });
      this.stybuf = { fb: target(c), color: c, maskFb: target(m, depth), mask: m, small, w: sw, h: sh, half: null };
    }
    if (this.progShadow) {
      // per pixel 8 bytes, twice: the depth as a float (it says which surface a value is for), the value and the normal
      const sd = [0, 1].map(() => tex(gl.R32F, gl.RED, gl.FLOAT)), sc = [0, 1].map(() => tex(gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE));
      const sf = [0, 1].map((i) => {
        const f = gl.createFramebuffer()!;
        gl.bindFramebuffer(gl.FRAMEBUFFER, f);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, sd[i], 0);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT1, gl.TEXTURE_2D, sc[i], 0);
        return f;
      });
      this.sh = { fb: sf, depth: sd, cast: sc, cur: 0, view: null, key: "", exact: true, moved: 0 };
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    if (this.xr) this.makeXbuf();
  }

  // -------------------------------------------------------------------------------------------- tunnel view
  /** Make the tunnel view ready (its programs and its target), so that turning it on costs no more than a frame. */
  enableXray() {
    if (this.xr || !this.cfg.xray || !this.idx.palette.tunnel) return;
    const gl = this.gl;
    this.xr = { look: this.make(FULL_VS, LOOK_FADE_FS), tun: this.make(TUN_VS, TUN_FS),
      veh: this.make(VEH_VS, XVEH_FS), inst: gl.createBuffer()!, size: gl.createBuffer()! };
    this.makeXbuf();
  }

  get xrayReady(): boolean { return this.xr !== null; }

  protected makeXbuf() {
    const gl = this.gl;
    if (this.xbuf) { gl.deleteTexture(this.xbuf.color); gl.deleteTexture(this.xbuf.depth); gl.deleteFramebuffer(this.xbuf.fb); }
    const tex = (internal: number, format: number, type: number) => {
      const t = gl.createTexture()!;
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texImage2D(gl.TEXTURE_2D, 0, internal, this.W, this.H, 0, format, type, null);
      for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      return t;
    };
    const color = tex(gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE);
    const depth = tex(gl.DEPTH_COMPONENT24, gl.DEPTH_COMPONENT, gl.UNSIGNED_INT);
    const fb = gl.createFramebuffer()!;
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, color, 0);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, depth, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    this.xbuf = { fb, color, depth };
  }

  /** The tubes of tunnels.json (the graph's tunnels, then the casemates), as one mesh. */
  setTunnels(data: TunnelsData) {
    const gl = this.gl;
    const m = tubeMesh(data, this.heading);
    if (this.tun) gl.deleteBuffer(this.tun.buf);
    const buf = gl.createBuffer()!;
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, m.data, gl.STATIC_DRAW);
    this.tun = { buf, vertices: m.vertices, graphVertices: m.graphVertices, range: data.depth_cm };
  }

  /** Step 5: the tubes and the vehicles in them over the faded city (or alone, for the checks' debug frames), then
   * the frame to the canvas. */
  protected tunnelPass(view: View, st: LightState, veh: VehicleInstances | null) {
    const gl = this.gl, xr = this.xr!, X = this.cfg.xray!, xbuf = this.xbuf!;
    const dbg = st.debug === DEBUG_XID || st.debug === DEBUG_XDEPTH;
    gl.bindFramebuffer(gl.FRAMEBUFFER, xbuf.fb);
    gl.drawBuffers([gl.COLOR_ATTACHMENT0]);
    gl.viewport(0, 0, this.W, this.H);
    gl.depthMask(true);
    gl.clearDepth(1);
    if (dbg) {
      const v = st.debug === DEBUG_XDEPTH ? 1 : 0;
      gl.clearColor(v, v, v, 1);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    } else gl.clear(gl.DEPTH_BUFFER_BIT);
    if (st.xray && this.tun) {
      const tun = this.tun, pal = this.idx.palette.tunnel;
      const rgb = (k: string) => pal[k].rgb.map((v) => v / 255);
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LESS);
      {
        const p = xr.tun;
        gl.useProgram(p.p);
        this.setView(p, view); this.setCam(p);
        p.f("uDepthRange", tun.range[0], tun.range[1]);
        gl.uniform3fv(p.u("uFloor"), new Float32Array([...rgb("floor"), ...rgb("casemate_floor")]));
        gl.uniform3fv(p.u("uWall"), new Float32Array([...rgb("wall"), ...rgb("casemate_wall")]));
        p.f("uDeep", ...rgb("deep")); p.f("uAxis", ...rgb("axis")); p.f("uInk", ...rgb("ink"));
        p.f("uTone", X.depth_step_m, X.depth_steps, X.deep_share);
        p.f("uLine", X.ink_px, X.axis_px, X.axis_min_px);
        p.i("uDebug", st.debug);
        const at = ([["aPos", 3, 0], ["aAttr", 4, 12], ["aIdx", 1, 28], ["aSegA", 3, 32], ["aSegB", 3, 44]] as [string, number, number][])
          .map(([name, n, o]) => [gl.getAttribLocation(p.p, name), n, o]).filter(([a]) => a >= 0);
        const stride = VERTEX_FLOATS * 4;
        gl.bindBuffer(gl.ARRAY_BUFFER, tun.buf);
        for (const [a, n, o] of at) {
          gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, n, gl.FLOAT, false, stride, o); gl.vertexAttribDivisor(a, 0);
        }
        gl.drawArrays(gl.TRIANGLES, 0, st.off.has("casemates") ? tun.graphVertices : tun.vertices);
        for (const [a] of at) gl.disableVertexAttribArray(a);
      }
      // the vehicles in a tunnel past its portal, against the tubes' depth only (rule 4)
      let n = 0;
      if (veh && veh.deep && !st.off.has("vehicles")) {
        for (let i = 0; i < veh.count; i++) {
          if (!veh.deep[i]) continue;
          this.xInst.set(veh.inst.subarray(i * 4, i * 4 + 4), n * 4);
          this.xSize.set(veh.size.subarray(i * 4, i * 4 + 4), n * 4);
          this.tiltScratch[n] = veh.tilt ? veh.tilt[i] : 0;
          n++;
        }
      }
      if (n) {
        const p = xr.veh;
        gl.useProgram(p.p);
        gl.depthFunc(gl.LEQUAL);
        this.setView(p, view); this.setCam(p);
        p.f("uDepthRange", tun.range[0], tun.range[1]);
        p.f("uEps", (this.cfg.vehicles.depth_eps_m as number));
        p.f("uSide", X.vehicle_side);
        p.i("uDebug", st.debug);
        gl.uniform3fv(p.u("uColours"), VEH_COLOURS);
        const aPos = gl.getAttribLocation(p.p, "aPos"), aNrm = gl.getAttribLocation(p.p, "aNrm");
        const aInst = gl.getAttribLocation(p.p, "aInst"), aSize = gl.getAttribLocation(p.p, "aSize");
        gl.bindBuffer(gl.ARRAY_BUFFER, this.cube.buf);
        gl.enableVertexAttribArray(aPos); gl.vertexAttribPointer(aPos, 3, gl.FLOAT, false, 24, 0); gl.vertexAttribDivisor(aPos, 0);
        gl.enableVertexAttribArray(aNrm); gl.vertexAttribPointer(aNrm, 3, gl.FLOAT, false, 24, 12); gl.vertexAttribDivisor(aNrm, 0);
        gl.bindBuffer(gl.ARRAY_BUFFER, xr.inst);
        gl.bufferData(gl.ARRAY_BUFFER, this.xInst.subarray(0, n * 4), gl.DYNAMIC_DRAW);
        gl.enableVertexAttribArray(aInst); gl.vertexAttribPointer(aInst, 4, gl.FLOAT, false, 0, 0); gl.vertexAttribDivisor(aInst, 1);
        gl.bindBuffer(gl.ARRAY_BUFFER, xr.size);
        gl.bufferData(gl.ARRAY_BUFFER, this.xSize.subarray(0, n * 4), gl.DYNAMIC_DRAW);
        gl.enableVertexAttribArray(aSize); gl.vertexAttribPointer(aSize, 4, gl.FLOAT, false, 0, 0); gl.vertexAttribDivisor(aSize, 1);
        const aTilt = this.tilts(p, this.tiltScratch.subarray(0, n));
        gl.drawArraysInstanced(gl.TRIANGLES, 0, this.cube.n, n);
        for (const a of [aInst, aSize, aTilt]) if (a >= 0) { gl.vertexAttribDivisor(a, 0); gl.disableVertexAttribArray(a); }
        gl.disableVertexAttribArray(aNrm);
      }
      this.stats.tunnelVehicles = n;
      gl.disable(gl.DEPTH_TEST);
    }
    gl.depthMask(false);
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, xbuf.fb);
    gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, null);
    gl.blitFramebuffer(0, 0, this.W, this.H, 0, 0, this.W, this.H, gl.COLOR_BUFFER_BIT, gl.NEAREST);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }

  // -------------------------------------------------------------------------------------------- cutaways
  /** Make the cutaways ready (their two programs), so that turning one on costs no more than its tiles. */
  enableCutaways() {
    if (this.cutProg || !this.idx.cutaways) return;
    this.cutProg = { layer: this.make(TILE_VS, CUT_LAYER_FS), win: this.make(WIN_CUT_VS, WIN_FS),
      light: this.make(FULL_VS, LIGHT_CUT_FS),
      style: this.make(FULL_VS, STYLE_LIGHT_CUT_FS) };
  }

  /** The cutaways drawn in a state: those asked for that the release has, none while layer 5 is off. */
  cutsOn(st: { off: Set<string>; cut?: string[] }): Cut[] {
    const all = this.idx.cutaways?.landmarks;
    if (!all || !this.cutProg || !st.cut?.length || st.off.has("buildings")) return [];
    const out = Object.keys(all).filter((n) => st.cut!.includes(n)).map((key) => ({ key, lm: all[key] })).slice(0, CUT_MAX);
    let ids = 0;
    return out.filter((c) => (ids += c.lm.replaces_index.length) <= CUT_IDS);
  }

  /** Layer 5's id tile (zoom z, name): loaded on first request; undefined until ready, null if there is none. */
  protected idTile(z: number, name: string): WebGLTexture | null | undefined {
    if (this.idx.layers.buildings?.tiles[String(z)]?.[name] === undefined) return null;
    const key = `${z}/${name}`;
    let t = this.idTiles.get(key);
    if (!t) {
      t = { ready: false, used: this.frameNo };
      this.idTiles.set(key, t);
      this.pending++;
      const tt = t;
      const gen = this.gen;
      fetchBin(`buildings/${key}.i.bin`, 512, 4)
        .then((d) => { if (d && gen === this.gen) tt.tex = this.texFrom(d, "rgba", false); tt.ready = true; })
        .catch(() => { tt.ready = true; })
        .finally(() => { this.pending--; this.onTile(); });
    }
    t.used = this.frameNo;
    return t.ready ? (t.tex ?? null) : undefined;
  }

  // -------------------------------------------------------------------------------------------- data
  /** The water's flow (v2/layers/flow.py, the release's flow.bin): four bytes a cell, row 0 the southernmost. */
  setFlow(A: Uint8Array) {
    const gl = this.gl, F = this.idx.flow;
    if (!F) return;
    this.flow = gl.createTexture()!;
    gl.bindTexture(gl.TEXTURE_2D, this.flow);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, F.width, F.height, 0, gl.RGBA, gl.UNSIGNED_BYTE, A);
    for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  }
  protected flow: WebGLTexture | null = null;

  protected shadowGrid?: ReleaseIndex["light"];
  protected shadowVersion = 0;

  /** `tops`: its coarse tops, where they were made before; they are returned. */
  setHeightMap(A: Uint8Array, B: Uint8Array, L = this.idx.light, tops?: Tops): Tops {
    const gl = this.gl;
    for (const texture of [this.hmA, this.hmB, this.hmTop]) gl.deleteTexture(texture);
    this.shadowGrid = L;
    this.shadowVersion++;
    const up = (d: Uint8Array) => {
      const t = gl.createTexture()!;
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, L.width, L.height, 0, gl.RGBA, gl.UNSIGNED_BYTE, d);
      for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.NEAREST);
      return t;
    };
    this.hmA = up(A); this.hmB = up(B);
    // the coarse tops the light pass asks before it reads the cells (heightmap.ts)
    const E = L.encoding;
    const C = tops ?? coarseTops(A, B, L.width, L.height, L.zbase, [E.building_unit_m, E.tree_unit_m, E.structure_unit_m], TOP_CELLS,
                         E.cover_steps ?? 0);
    this.hmTop = gl.createTexture()!;
    gl.bindTexture(gl.TEXTURE_2D, this.hmTop);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RG32F, C.width, C.height, 0, gl.RG, gl.FLOAT, C.data);
    for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.NEAREST);
    for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
    this.zTop = C.zTop;
    return C;
  }

  setWindows(data: Float32Array, seeded = false) {
    if (!seeded) {
      const rows = new Float32Array(data.length / 8 * 9);
      for (let i = 0; i < data.length / 8; i++) {
        rows.set(data.subarray(i * 8, i * 8 + 8), i * 9);
        rows[i * 9 + 8] = i;
      }
      data = rows;
    }
    const gl = this.gl;
    if (this.winBuf) gl.deleteBuffer(this.winBuf);                // a turn gives the other heading's
    this.winBuf = gl.createBuffer()!;
    gl.bindBuffer(gl.ARRAY_BUFFER, this.winBuf);
    gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
    this.winCount = data.length / 9;
  }

  /** The street lamps (lights.ts streetLamps): `floats` numbers a lamp, in the kinds of the release's
   * night.lamp_kinds (the names of their models). */
  setLamps(data: Float32Array, floats = 3, kinds: string[] = []) {
    const gl = this.gl;
    const S = streetLamps(data, floats, this.cfg.night.lights);
    this.lamps = { ...S, kinds };
    this.lampBuf = gl.createBuffer()!;
    gl.bindBuffer(gl.ARRAY_BUFFER, this.lampBuf);
    gl.bufferData(gl.ARRAY_BUFFER, S.head, gl.STATIC_DRAW);
    this.lampCount = S.n;
    this.lampPts = S.head;
    this.lampsNear = null;
    this.lampModels();
  }

  /** The lamps as things: their models' instances, in runs of one model (once both the lamps and the models are
   * there). */
  protected lampModels() {
    const gl = this.gl, S = this.lamps;
    if (this.lampThings) { gl.deleteBuffer(this.lampThings.buf); this.lampThings = null; }
    if (!S || !this.modelKind.length) return;
    const runs: ModelRun[] = [], out = new Float32Array(S.n * 8), ids = new Int32Array(S.n);
    let n = 0;
    S.kinds.forEach((name, k) => {
      const m = this.modelKind.indexOf(name);
      if (m < 0) return;
      const first = n;
      for (let i = 0; i < S.n; i++) if (S.kind[i] === k) { out.set(S.inst.subarray(i * 4, i * 4 + 4), n * 8); out.set([1, 1, 1, 1], n * 8 + 4); ids[n] = i; n++; }
      if (n > first) runs.push([m, first, n - first]);
    });
    if (!n) return;
    const buf = gl.createBuffer()!;
    this.lampThings = { buf, runs: [], key: `lamps ${n}`, all: out, of: runs, ids };
    this.lampsNear = null;
  }

  /** Takes the lamps in and round the view for this frame: a city has tens of thousands, and a view shows a few hundred. They are taken
   *  with half a view to spare on each side, and again once the view leaves that. */
  protected nearLamps(view: View) {
    const gl = this.gl, S = this.lamps, T = this.lampThings;
    if (!S) return;
    // a place's map pixel is a sum of its three numbers: found once here, not for each lamp
    const c = this.idx.camera, at = (x: number, y: number, z: number) => project(x, y, z, this.heading, c.frame, c.mpp);
    const o = at(0, 0, 0), X = at(1, 0, 0), Y = at(0, 1, 0), Z = at(0, 0, 1), k = [X, Y, Z].map((v) => [v[0] - o[0], v[1] - o[1]]);
    const w = this.W / 2 / view.scale, h = this.H / 2 / view.scale, cam = k.flat().map((v) => v.toFixed(5)).join(), B = this.lampsNear?.box;
    if (B && this.lampsNear!.cam === cam && view.cx - w >= B[0] && view.cy - h >= B[1] && view.cx + w <= B[2] && view.cy + h <= B[3] && B[2] - B[0] <= w * 8) return;
    const box = [view.cx - w * 1.5, view.cy - h * 1.5, view.cx + w * 1.5, view.cy + h * 1.5];
    // (a lamp outside the view still throws its light and its post's shadow into it)
    const reach = Math.max(this.cfg.march.cast?.reach_m ?? 0, S.reach.reduce((a, b) => Math.max(a, b), 0)) + 15, r = reach / c.mpp;
    const near = new Uint8Array(S.n), ids: number[] = [];
    for (let i = 0; i < S.n; i++) {
      const x = S.head[i * 3], y = S.head[i * 3 + 1], z = S.head[i * 3 + 2];
      const mx = o[0] + x * k[0][0] + y * k[1][0] + z * k[2][0], my = o[1] + x * k[0][1] + y * k[1][1] + z * k[2][1];
      if (mx > box[0] - r && mx < box[2] + r && my > box[1] - r && my < box[3] + r) { near[i] = 1; ids.push(i); }
    }
    const K = this.cfg.night.lights?.lamp_kinds, cast = new Float32Array(ids.length * 8);
    let n = 0;
    if (K) for (const i of ids) {
      const q = K[S.kind[i]];
      if (!q || !q.post_m) continue;
      cast.set([S.inst[i * 4], S.inst[i * 4 + 1], S.inst[i * 4 + 2], 0, q.post_m, q.post_m, q.head_m, 0], n * 8); n++;
    }
    this.lampsNear = { ids, cast: cast.subarray(0, n * 8), box, cam };
    if (!T) return;
    const out = new Float32Array(ids.length * 8), runs: ModelRun[] = [];
    let at8 = 0;
    for (const [m, first, count] of T.of) {
      const from = at8;
      for (let i = first; i < first + count; i++) if (near[T.ids[i]]) { out.set(T.all.subarray(i * 8, i * 8 + 8), at8 * 8); at8++; }
      if (at8 > from) runs.push([m, from, at8 - from]);
    }
    gl.bindBuffer(gl.ARRAY_BUFFER, T.buf);
    gl.bufferData(gl.ARRAY_BUFFER, out.subarray(0, at8 * 8), gl.DYNAMIC_DRAW);
    T.runs = runs;
  }

  private objCasts: { of: object; sizes: object; data: Float32Array; z: [number, number]; wide: number } | null = null;
  /** The boxes of all the day's objects as CAST_FS takes them, worked out when they change: their heights, and the widest of them. */
  private objectCasts(objs: NonNullable<typeof this.objects>, cones: string[]) {
    if (this.objCasts?.of === objs && this.objCasts.sizes === this.modelSize) return this.objCasts;
    let most = 0, n = 0;
    for (const r of objs.runs) most += r[2] * (this.modelCast[r[0]]?.length || 1);
    const data = new Float32Array(most * 8);
    for (const [m, first, count] of objs.runs) {
      const size = this.modelSize[m];
      if (!size) continue;
      const things = this.modelCast[m];
      for (let i = first; i < first + count; i++) {
        const k = objs.inst[i * 8 + 7] > 0 ? objs.inst[i * 8 + 7] : 1;
        if (things) {
          // each thing of the model where it stands: its middle turned by the model's heading
          const x = objs.inst[i * 8], y = objs.inst[i * 8 + 1], z = objs.inst[i * 8 + 2], h = objs.inst[i * 8 + 3];
          const c = Math.cos(h), s = Math.sin(h);
          for (const t of things) {
            data.set([x + (t[0] * c - t[1] * s) * k, y + (t[0] * s + t[1] * c) * k, z + (t[6] ?? 0) * k, h, t[2] * k, t[3] * k, t[4] * k, t[5]], n * 8);
            n++;
          }
          continue;
        }
        data.set(objs.inst.subarray(i * 8, i * 8 + 4), n * 8);
        data.set([size[0] * k, size[1] * k, size[2] * k, cones.includes(this.modelKind[m]) || this.modelCone[m] ? 1 : 0], n * 8 + 4);
        n++;
      }
    }
    const z: [number, number] = [Infinity, -Infinity];
    let wide = 0;
    for (let k = 0; k < n * 8; k += 8) { z[0] = Math.min(z[0], data[k + 2]); z[1] = Math.max(z[1], data[k + 2] + data[k + 6]); wide = Math.max(wide, Math.hypot(data[k + 4], data[k + 5]), data[k + 6]); }
    return this.objCasts = { of: objs, sizes: this.modelSize, data: data.subarray(0, n * 8), z, wide };
  }

  /**
   * The mask of the shadows the vehicles and the events' objects cast this frame (CAST_FS), into this.dyn; false
   * when there is none to draw (the sun down, the light off, nothing there).
   */
  protected castPass(view: View, st: LightState, veh: VehicleInstances | null): boolean {
    const gl = this.gl, cfg = this.cfg, C = cfg.march.cast;
    if (!C || !this.dyn || st.el <= C.min_el_deg || st.off.has("light") || st.off.has("shadows") || st.off.has("cast")) return false;
    const objs = this.objects;
    const still = this.parked?.casts;
    let need = (veh ? veh.count : 0) * 8 + (veh?.casts?.length ?? 0) + (still?.length ?? 0);
    if (!need && !objs?.runs.length && !(this.lamps && this.lampThings)) return false;
    if (this.castData.length < need) this.castData = new Float32Array(need);
    const out = this.castData;
    let n = 0;
    if (veh) for (let i = 0; i < veh.count; i++) {
      if (veh.deep?.[i] || !veh.size[i * 4]) continue;
      out.set(veh.inst.subarray(i * 4, i * 4 + 4), n * 8);
      out.set(veh.size.subarray(i * 4, i * 4 + 3), n * 8 + 4);
      out[n * 8 + 7] = 2; n++;          // what moves: a lighter, shorter shadow (CAST_FS)
    }
    if (veh?.casts) { out.set(veh.casts, n * 8); n += veh.casts.length / 8; }
    if (still) { out.set(still, n * 8); n += still.length / 8; }
    // a lamp's post casts a thin shadow
    const posts = this.lampsNear?.cast;
    if (posts && this.lampThings && !st.off.has("lamps")) {
      if (this.castData.length < need + posts.length) { const big = new Float32Array(need + posts.length); big.set(this.castData.subarray(0, n * 8)); this.castData = big; }
      this.castData.set(posts, n * 8);
      n += posts.length / 8;
    }
    if (objs && objs.runs.length) {
      const all = this.objectCasts(objs, C.cones), D = all.data, F = this.idx.camera, m = C.reach_m + all.wide;
      if (this.castData.length < n * 8 + D.length) { const big = new Float32Array(n * 8 + D.length); big.set(this.castData.subarray(0, n * 8)); this.castData = big; }
      // (only those whose shadow can fall into the view: a city has thousands)
      const g = groundBox(view.cx, view.cy, this.W / view.scale, this.H / view.scale, all.z[0] - m, all.z[1] + m, this.heading, F.frame, F.mpp);
      for (let k = 0; k < D.length; k += 8) {
        if (D[k] < g[0] - m || D[k] > g[2] + m || D[k + 1] < g[1] - m || D[k + 1] > g[3] + m) continue;
        for (let q = 0; q < 8; q++) this.castData[n * 8 + q] = D[k + q];
        n++;
      }
    }
    if (!n) return false;
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.dyn.fb);
    gl.drawBuffers([gl.COLOR_ATTACHMENT0]);
    gl.disable(gl.DEPTH_TEST);
    gl.depthMask(false);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    const p = this.progCast;
    gl.useProgram(p.p);
    this.setView(p, view); this.setCam(p);
    p.f("uSunV", st.sun[0], st.sun[1], st.sun[2]);
    p.f("uReach", C.reach_m);
    const mv = cfg.moving ?? { shadow_share: 1, shadow_reach_h: 1e3, shadow_fade: 1 };
    p.f("uMoving", mv.shadow_share, mv.shadow_reach_h, mv.shadow_fade, cfg.airy?.shadow_share ?? 1);
    // where two shadows meet the darker one is seen (a car's light shadow in a chalet's is the chalet's)
    gl.enable(gl.BLEND); gl.blendEquation(gl.MAX); gl.blendFunc(gl.ONE, gl.ONE);
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.gbuf.depth); p.i("uDepth", 0);
    this.bindQuad(p);
    this.castBuf ??= gl.createBuffer()!;
    gl.bindBuffer(gl.ARRAY_BUFFER, this.castBuf);
    gl.bufferData(gl.ARRAY_BUFFER, this.castData.subarray(0, n * 8), gl.DYNAMIC_DRAW);
    const at = ["aA", "aB"].map((name) => gl.getAttribLocation(p.p, name));
    at.forEach((a, i) => { gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 4, gl.FLOAT, false, 32, i * 16); gl.vertexAttribDivisor(a, 1); });
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, n);
    for (const a of at) { gl.vertexAttribDivisor(a, 0); gl.disableVertexAttribArray(a); }
    gl.blendEquation(gl.FUNC_ADD); gl.disable(gl.BLEND);
    return true;
  }

  /**
   * The lamps of this frame as LIGHTS_VS takes them (twelve floats each), into lightData; returns how many. The
   * street lamps in view, each shining all round; a vehicle's headlamps as one cone ahead of its front, its tail
   * lamps as a small red glow behind it, a blue lamp flashing twice a second on a vehicle on a call.
   */
  protected offLamps = false;
  protected lights(view: View, veh: VehicleInstances | null, sec: number): number {
    const N = this.cfg.night, L = N.lights;
    if (!L) return 0;
    const need = ((this.lampPts?.length ?? 0) / 3 + (veh?.count ?? 0) * 3) * 12;
    if (this.lightData.length < need) this.lightData = new Float32Array(need);
    const out = this.lightData;
    let n = 0;
    const put = (x: number, y: number, z: number, reach: number, dx: number, dy: number, dz: number, cone: number, col: number[], k: number) => {
      out.set([x, y, z, reach, dx, dy, dz, cone, col[0], col[1], col[2], k], n * 12); n++;
    };
    // what the screen shows, in local metres, and a lamp's reach beyond it
    const cam = this.idx.camera, mpp = cam.mpp, h = this.heading;
    const inView = (x: number, y: number, z: number, reach: number) => {
      const [mx, my] = project(x, y, z, h, cam.frame, mpp), r = reach / mpp;
      const hw = this.W / 2 / view.scale + r, hh = this.H / 2 / view.scale + r;
      return Math.abs(mx - view.cx) < hw && Math.abs(my - view.cy) < hh;
    };
    const S = this.lamps;
    if (S && !this.offLamps) for (const i of this.lampsNear?.ids ?? []) {
      const x = S.head[i * 3], y = S.head[i * 3 + 1], z = S.head[i * 3 + 2];
      // the light is just under the lantern, so that the lantern's own floor does not turn it away
      if (inView(x, y, z, S.reach[i])) put(x, y, z - 0.3, S.reach[i], 0, 0, 0, -2, L.lamp_rgb, S.light[i]);
    }
    if (veh) n = vehicleLights(L, veh, sec, out, n, inView);
    return n;
  }

  // A tile's textures come from a pool and go back to it when the tile is evicted: making and deleting a texture
  // for every tile that arrives stalled a frame for up to 60 ms while panning. Each is made once, at its size, and
  // filled again (texSubImage2D).
  protected texPool = new Map<string, WebGLTexture[]>();
  protected texKind = new Map<WebGLTexture, string>();
  protected texFrom(data: Uint8Array | ImageBitmap, fmt: "rgba" | "r", linear: boolean) {
    const gl = this.gl, kind = `${fmt} ${linear ? 1 : 0}`;
    let t = this.texPool.get(kind)?.pop();
    if (!t) {
      t = gl.createTexture()!;
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texStorage2D(gl.TEXTURE_2D, 1, fmt === "rgba" ? gl.RGBA8 : gl.R8, 512, 512);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, linear ? gl.LINEAR : gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      this.texKind.set(t, kind);
    } else gl.bindTexture(gl.TEXTURE_2D, t);
    if (data instanceof Uint8Array) gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 512, 512, fmt === "rgba" ? gl.RGBA : gl.RED, gl.UNSIGNED_BYTE, data);
    else gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, gl.RGBA, gl.UNSIGNED_BYTE, data);
    return t;
  }
  protected texFree(t: WebGLTexture) {
    const kind = this.texKind.get(t);
    const pool = kind ? (this.texPool.get(kind) ?? this.texPool.set(kind, []).get(kind)!) : null;
    if (pool && pool.length < TEX_POOL) pool.push(t);
    else { this.texKind.delete(t); this.gl.deleteTexture(t); }
  }

  /** A layer's tile: loaded on first request; undefined until ready, null if the layer has no such tile.
   *  load false: it is not asked for, only used if it is there. */
  /** The trees are leafless (LightState.bare) and the release has their tiles. */
  protected bare = false;
  /** The tile set a layer is drawn from now: the bare trees', and the merged set made with them, when the trees
   * are leafless (layer-07-trees.md, "Bare trees"). */
  protected setOf(layer: string): string {
    return this.bare && (layer === "trees" || layer === "far") ? `${layer}_bare` : layer;
  }

  tile(layer: string, z: number, name: string, load = true): TileTex | null | undefined {
    layer = this.setOf(layer);
    const cut = layer.startsWith("cutaways/") ? this.idx.cutaways?.landmarks[layer.slice(9)] : undefined;
    const li = cut ? { tiles: cut.tiles, files: this.idx.cutaways!.files } : this.idx.layers[layer];
    const dmin = li?.tiles[String(z)]?.[name];
    if (dmin === undefined) return null;
    const key = `${layer}/${z}/${name}`;
    let t = this.tiles.get(key);
    if (!t && !load) return undefined;
    if (!t) {
      t = { dmin, ready: false, used: this.frameNo };
      this.tiles.set(key, t);
      this.pending++;
      const tt = t;
      const base = `${layer}/${z}/${name}`;
      const hasK = li.files.includes("k.bin");
      // a tile whose turn to load comes when no frame has asked for it lately is not loaded (the view moved on)
      const gen = this.gen;
      const wanted = () => gen === this.gen && this.frameNo - tt.used <= STALE_FRAMES;
      // the coarse first (rank: the zoom, above every other file's 0): one covers many of the view's tiles
      const rank = z + 1;
      Promise.all([layer === "buffers" ? Promise.resolve(null) : fetchImage(`${base}.c.webp`, wanted, rank),
        fetchBin(`${base}.g.bin`, 512, 4, wanted, rank), hasK ? fetchBin(`${base}.k.bin`, 512, 1, wanted, rank) : Promise.resolve(null)])
        .then(([c, g, k]) => {
          // uploaded to the GPU in a frame's own time, a few at a time (render: UPLOAD_MS a frame)
          if (gen !== this.gen) { if (c) c.close(); return; }        // a tile of the release before a turn
          this.uploads.push({ rank, run: () => {
            if (c) tt.c = this.texFrom(c, "rgba", true);
            if (g) tt.g = this.texFrom(g, "rgba", false);
            if (k) tt.k = this.texFrom(k, "r", false);
            tt.ready = true;
            if (c) c.close();
          } });
          this.failures.delete(key);
        })
        .catch((e) => {
          // Not loaded. The tile is forgotten, so that the next frame that needs it asks for it again: at once if
          // it was dropped as no longer wanted, after a wait if the network failed (it was never asked for again
          // before, and the view kept its hole).
          const forget = () => { if (this.tiles.get(key) === tt) this.tiles.delete(key); };
          if (e instanceof Stale) return forget();
          tt.failed = true;
          const n = (this.failures.get(key) ?? 0) + 1;
          this.failures.set(key, n);
          setTimeout(() => { forget(); this.onTile(); }, retryWaitMs(n));
        })
        .finally(() => { this.pending--; this.onTile(); });
    }
    t.used = this.frameNo;
    return t.ready ? t : undefined;
  }

  /** The tiles no frame has used lately are let go, the longest unused first, while the textures of all the tiles
   *  held are over TILES_MB. (It was 900 tiles whatever their size: up to 2 GB of textures after some panning.) */
  protected evict() {
    const gl = this.gl;
    const size = (t: TileTex) => ((t.c ? 4 : 0) + (t.g ? 4 : 0) + (t.k ? 1 : 0)) * 512 * 512 / 2 ** 20;
    let held = 0;
    for (const t of this.tiles.values()) held += size(t);
    this.stats.tilesMB = held;
    if (held > TILES_MB) {
      const old = [...this.tiles.entries()].filter(([, t]) => t.ready && this.frameNo - t.used > 2).sort((a, b) => a[1].used - b[1].used);
      for (const [k, t] of old) {
        if (held <= TILES_MB) break;
        for (const x of [t.c, t.g, t.k]) if (x) this.texFree(x);
        this.tiles.delete(k);
        held -= size(t);
      }
    }
    for (const [k, t] of this.idTiles) {
      if (!t.ready || this.frameNo - t.used <= 120) continue;
      if (t.tex) gl.deleteTexture(t.tex);
      this.idTiles.delete(k);
    }
  }

  level(view: View): number {
    const z = Math.floor(Math.log2((this.idx.detail ?? 1) / Math.max(view.scale, 1e-6)) + 0.25);
    return Math.max(0, Math.min(this.idx.levels, z));
  }

  visibleTiles(view: View, z: number): [number, number][] {
    const size = 512 * levelScale(this.idx, z);
    const x0 = view.cx - this.W / 2 / view.scale, x1 = view.cx + this.W / 2 / view.scale;
    const y0 = view.cy - this.H / 2 / view.scale, y1 = view.cy + this.H / 2 / view.scale;
    const out: [number, number][] = [];
    for (let ty = Math.floor(y0 / size); ty <= Math.floor(y1 / size); ty++)
      for (let tx = Math.floor(x0 / size); tx <= Math.floor(x1 / size); tx++) out.push([tx, ty]);
    return out;
  }

  /** The merged set (named far: it began as the far zooms') is drawn while every colour layer is on and no cutaway
   *  is (it has no ids to cut by): one tile in place of seven. ?off=merged draws the layers themselves, for the
   *  checks; a release made before the set covered every zoom has it from its from_zoom out. */
  useFar(z: number, off: Set<string>, cuts = 0): boolean {
    const f = this.idx.layers.far;
    return !!f && !cuts && !off.has("merged") && z >= (f.from_zoom ?? 0) && !Object.keys(LAYER_ID).some((L) => off.has(L));
  }

  /** Tiles of the view not yet loaded (for "first view drawn" timing). */
  missing(view: View, off: Set<string>, cut?: string[]): number {
    const z = this.level(view);
    const cuts = this.cutsOn({ off, cut });
    let n = 0;
    for (const [tx, ty] of this.visibleTiles(view, z)) {
      for (const L of this.useFar(z, off, cuts.length) ? ["far"] : Object.keys(LAYER_ID)) {
        if (off.has(L)) continue;
        if (this.tile(L, z, `${tx}_${ty}`) === undefined) n++;
      }
      for (const c of cuts) {
        if (!tileMeets(c.lm.bbox_px, z, tx, ty)) continue;
        if (this.tile(`cutaways/${c.key}`, z, `${tx}_${ty}`) === undefined) n++;
        if (this.idTile(z, `${tx}_${ty}`) === undefined) n++;
      }
    }
    return n;
  }

  // -------------------------------------------------------------------------------------------- frame
  protected setView(p: Prog, view: View) {
    p.f("uView", view.cx, view.cy, view.scale, 0);
    p.f("uSize", this.W, this.H);
  }

  protected setCam(p: Prog) {
    const c = this.idx.camera;
    p.f("uFrame", c.frame.sx0, c.frame.sy1);
    p.f("uMpp", c.mpp);
    p.f("uDepthRange", this.idx.depth_cm[0], this.idx.depth_cm[1]);
    p.f("uHead", ...headingCS(this.heading));
  }

  /** The camera's heading (heading.ts): the release's (releases before it: 0). */
  get heading(): number { return this.idx.camera.heading ?? 0; }

  /** Another release of the same map, seen from another heading (a turn): its tiles, its camera, its depths. What
   *  the world holds and the light needs (the height map, the flow, the lamps, the models, the vehicles) stays;
   *  the windows and the tubes, which are kept for the camera's way, are given again (setWindows, setTunnels). */
  protected gen = 0;
  setRelease(idx: ReleaseIndex) {
    this.idx = idx;
    this.gen++;
    for (const t of this.tiles.values()) for (const x of [t.c, t.g, t.k]) if (x) this.texFree(x);
    this.tiles.clear();
    for (const t of this.idTiles.values()) if (t.tex) this.gl.deleteTexture(t.tex);
    this.idTiles.clear();
    this.uploads = [];
    this.failures.clear();
    if (this.sh) this.sh.key = "";                 // the kept shadows were for the other view
    this.winCount = 0;
  }

  protected bindQuad(p: Prog) {
    const gl = this.gl;
    const a = gl.getAttribLocation(p.p, "aCorner");
    gl.bindBuffer(gl.ARRAY_BUFFER, this.quad);
    gl.enableVertexAttribArray(a);
    gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
    gl.vertexAttribDivisor(a, 0);
    return a;
  }

  /** The march's inputs (MARCH_GLSL): the height map's textures from unit `unit` on, and what casts shadows. */
  protected setMarch(p: Prog, unit: number, st: LightState) {
    const gl = this.gl, cfg = this.cfg;
    [this.hmA, this.hmB, this.hmTop].forEach((x, i) => {
      gl.activeTexture(gl.TEXTURE0 + unit + i); gl.bindTexture(gl.TEXTURE_2D, x); p.i(["uHmA", "uHmB", "uHmTop"][i], unit + i);
    });
    const L = this.shadowGrid ?? this.idx.light, o = this.idx.camera.origin_en;
    p.f("uHm", L.e0 - o[0], L.n0 - o[1], L.step, L.zbase);
    p.i("uHmSize", L.width, L.height);
    p.f("uHmUnits", L.encoding.building_unit_m, L.encoding.tree_unit_m, L.encoding.structure_unit_m);
    p.f("uMarch", cfg.march.t0_m, cfg.march.growth, cfg.march.steps, cfg.march.bias_m);
    p.f("uNormalOff", cfg.march.normal_m ?? 0);
    p.f("uRefine", cfg.march.refine ?? 1);
    p.f("uHmCover", L.encoding.cover_steps ?? 0);
    p.f("uHmTopCells", TOP_CELLS);
    p.f("uZTop", this.zTop);
    p.f("uSources", ...this.sources(st));
  }

  /** Whether the art style is on: not for a debug frame, nor with the look or the light switched off. */
  protected styleOn(st: LightState): boolean {
    return st.debug === 0 && !["style", "look", "light"].some((n) => st.off.has(n));
  }

  /** The windows of the frame, as the style's light pass needs them (style.ts WINMASK_FS), into this.stybuf. */
  protected bindWindows(p: Prog) {
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, this.winBuf);
    const attrs = ["aA", "aB", "aRow"].map(n => gl.getAttribLocation(p.p, n));
    attrs.forEach((a, i) => {
      gl.enableVertexAttribArray(a);
      gl.vertexAttribPointer(a, i === 2 ? 1 : 4, gl.FLOAT, false, 36, i * 16);
      gl.vertexAttribDivisor(a, 1);
    });
    return attrs;
  }

  /** Whether the fronts are drawn without their openings (three/world.ts, from afar). */
  protected plainFronts(_view: View): boolean { return false; }

  /** How far behind what is drawn a window may lie and still show (m). */
  protected windowEps(_view: View): number { return this.cfg.night.depth_eps_m; }

  protected windowMask(view: View, st: LightState) {
    const gl = this.gl, cfg = this.cfg;
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.stybuf!.maskFb);
    gl.drawBuffers([gl.COLOR_ATTACHMENT0]);
    gl.disable(gl.BLEND);
    gl.depthMask(false);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    if (!this.winBuf || !this.winCount || st.off.has("buildings")) return;
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    const p = this.sty.mask;
    gl.useProgram(p.p);
    this.setView(p, view); this.setCam(p);
    p.f("uEps", this.windowEps(view));
    const share = litShare(cfg, st.hour, STYLE_LIT), night = !st.off.has("night") && duskFactor(cfg.night.lights!, st.el) > 0;
    p.f("uLit", night ? share.homes : -1, night ? share.shops : -1, 7.0, st.hour);
    p.f("uGrow", 0.04);
    this.bindQuad(p);
    const at = this.bindWindows(p);
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, this.winCount);
    for (const a of at) { gl.vertexAttribDivisor(a, 0); gl.disableVertexAttribArray(a); }
    gl.disable(gl.DEPTH_TEST);
  }

  /** The style's last passes (style.ts): lines and fog, a small soft copy, and the canvas. */
  protected stylePass(view: View, st: LightState, day: number) {
    const gl = this.gl, cfg = this.cfg, B = this.stybuf!, lk = cfg.look;
    gl.disable(gl.BLEND); gl.disable(gl.DEPTH_TEST);
    const from = (p: Prog, names: string[], tex: WebGLTexture[]) => names.forEach((n, i) => {
      gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, tex[i]); p.i(n, i);
    });
    const dpr = typeof devicePixelRatio === "number" ? devicePixelRatio : 1;
    {
      const p = this.sty.look, w = st.off.has("weather") ? null : st.weather, W = cfg.weather;
      gl.bindFramebuffer(gl.FRAMEBUFFER, B.fb);
      gl.useProgram(p.p);
      this.setView(p, view); this.setCam(p); this.bindQuad(p);
      from(p, ["uLit", "uNormal", "uDepth", "uAlbedo"], [this.litbuf.color, this.gbuf.normal, this.gbuf.depth, this.gbuf.albedo]);
      p.f("uDay", day);
      p.f("uGlow", st.off.has("night") ? 0 : 1 - day);
      // from far off a house is a few pixels: its lines grow fainter, so the city is colour and not all line
      p.f("uInkK", lk.ink_depth_m, this.pixelStep(view), lk.ink_normal_cos, Math.min(1, 0.35 + 0.65 * view.scale / dpr));
      p.f("uInkW", dpr >= 1.5 && view.scale >= 0.75 * dpr ? (day > 0.5 ? 3 : 2) : 1);
      p.f("uLimbInk", this.bare ? (lk.limb_ink ?? 0) : 0);
      p.f("uFog", w?.fog ?? 0, 0, W?.fog_low_m ?? 250, W?.fog_high_m ?? 300);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }
    const focus = this.softFocus && !st.off.has("focus") ? focusAt(view.scale / dpr) : 0;
    const lens = focus > 0 || this.softFocus ? 0 : (1 - 0.35 * day) * Math.min(1, Math.max(0, view.scale / dpr - 0.4));
    if (day < 1 || lens > 0) {
      const p = this.sty.blur;
      gl.useProgram(p.p);
      gl.viewport(0, 0, B.w, B.h);
      this.bindQuad(p);
      p.f("uOut", B.w, B.h);
      [[B.color, 1 / B.w, 0], [B.small[0].tex, 0, 1 / B.h]].forEach(([t, x, y], i) => {
        gl.bindFramebuffer(gl.FRAMEBUFFER, B.small[i].fb);
        from(p, ["uSrc"], [t as WebGLTexture]);
        p.f("uStep", 0.6 * (x as number), 0.6 * (y as number));
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      });
      gl.viewport(0, 0, this.W, this.H);
    }
    if (focus > 0) {
      B.half ??= (() => {
        const t = gl.createTexture()!, f = gl.createFramebuffer()!, w = Math.max(1, this.W >> 1), h = Math.max(1, this.H >> 1);
        gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, t);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
        for (const q of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, q, gl.LINEAR);
        for (const q of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, q, gl.CLAMP_TO_EDGE);
        gl.bindFramebuffer(gl.FRAMEBUFFER, f);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
        return { fb: f, tex: t, w, h };
      })();
      const p = this.progFocus ??= this.make(FOCUS_VS, FOCUS_FS), [S, C] = tiltSC();
      gl.bindFramebuffer(gl.FRAMEBUFFER, B.half.fb);
      gl.viewport(0, 0, B.half.w, B.half.h);
      gl.useProgram(p.p);
      this.setCam(p); this.bindQuad(p);
      from(p, ["uSrc", "uDepth"], [B.color, this.gbuf.depth]);
      p.f("uOut", B.half.w, B.half.h);
      // (the ground runs away from the picture's middle to its top by so much depth; looked at from right above, houses' heights count instead)
      const up = this.H / 2 / view.scale * this.idx.camera.mpp;
      p.f("uFocus", FOCUS.radius * dpr * focus, up * Math.max(C / S, 0.5), FOCUS.bright[0] * day + FOCUS.bright[1] * (1 - day), 0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.viewport(0, 0, this.W, this.H);
    }
    const p = this.sty.post;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.useProgram(p.p);
    this.setView(p, view); this.bindQuad(p);
    from(p, ["uSrc", "uBlur", "uSoft"], [B.color, B.small[1].tex, focus > 0 ? B.half!.tex : B.small[1].tex]);
    p.f("uSoftOn", focus > 0 ? 1 : 0);
    p.f("uLens", lens);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }

  /** What casts shadows now: terrain, buildings, trees, structures (1/0); nothing until the height map is loaded. */
  protected sources(st: LightState): [number, number, number, number] {
    const ready = this.hmA !== null;
    return [ready && !(st.off.has("ground") && st.off.has("relief") && st.off.has("water")) ? 1 : 0,
      // (leafless trees cast no crown's shadow; the height map does not say which crowns are a conifer's, so in
      // the leafless months no crown casts one)
      ready && !st.off.has("buildings") ? 1 : 0, ready && !st.off.has("trees") && !this.bare ? 1 : 0,
      ready && !(st.off.has("structures") && st.off.has("transport")) ? 1 : 0];
  }

  /** The models' mesh: ten floats a vertex, and each model's first vertex and count. */
  setModels(vertices: Float32Array, first: number[], count: number[], sizes: number[][] = [], kinds: string[] = [], turns: ModelTurn[][] = [], cones: boolean[] = [],
    casts: (number[][] | null)[] = []) {
    this.modelSize = sizes; this.modelKind = kinds; this.modelCone = cones; this.modelCast = casts;
    // a model's turning parts as MODEL_VS takes them: sixteen pivots (w: 1 turns, 2 carried, 3 waves), axes (w: speed),
    // anchors (a wave's: its length, its amplitude, its wave number)
    this.modelTurns = turns.map((T) => {
      if (!T || !T.length) return null;
      const P = new Float32Array(64), A = new Float32Array(64), Q = new Float32Array(64);
      T.slice(0, 16).forEach((t, i) => {
        P.set([...t.pivot, t.wave ? 3 : t.anchor ? 2 : 1], i * 4); A.set([...t.axis, t.rad_s], i * 4);
        Q.set([...(t.wave ?? t.anchor ?? [0, 0, 0]), 0], i * 4);
      });
      return { P, A, Q };
    });
    queueMicrotask(() => this.lampModels());              // (after the mesh below is set)
    const gl = this.gl;
    const buf = gl.createBuffer()!;
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, vertices, gl.STATIC_DRAW);
    this.mesh = { buf, first, count };
  }

  /** The objects standing on the map now (the events of the day): eight floats an instance, in runs of one model.
   * key: what they are, for the kept shadows (they are part of what the shadows fall on). */
  setObjects(inst: Float32Array | null, runs: ModelRun[], key: string) {
    const gl = this.gl;
    if (this.objects) gl.deleteBuffer(this.objects.buf);
    this.objects = null;
    if (!inst || !runs.length) return;
    const buf = gl.createBuffer()!;
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, inst, gl.STATIC_DRAW);
    this.objects = { buf, runs, key, inst };
  }

  /** The cars standing in car parks round the view (parked.ts): instances of one model, their boxes' shadows, and what they are for the kept shadows. */
  protected parked: { buf: WebGLBuffer; runs: ModelRun[]; casts: Float32Array; key: string } | null = null;
  setParked(inst: Float32Array | null, model = -1, casts = new Float32Array(0), key = "") {
    const gl = this.gl, buf = this.parked?.buf ?? gl.createBuffer()!;
    if (!inst || model < 0 || !inst.length) { gl.deleteBuffer(buf); this.parked = null; return; }
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, inst, gl.DYNAMIC_DRAW);
    this.parked = { buf, runs: [[model, 0, inst.length / 8]], casts, key };
  }

  /** The rise of each box of a VEH_VS draw (an instance's one float; none: level). Returns the attribute. */
  protected tilts(p: Prog, data: Float32Array | null): number {
    const gl = this.gl, a = gl.getAttribLocation(p.p, "aTilt");
    if (a < 0) return a;
    if (!data) { gl.disableVertexAttribArray(a); gl.vertexAttrib1f(a, 0); return -1; }
    gl.bindBuffer(gl.ARRAY_BUFFER, this.tiltBuf);
    gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW);
    gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 1, gl.FLOAT, false, 0, 0); gl.vertexAttribDivisor(a, 1);
    return a;
  }

  /** Models into the G-buffer (MODEL_VS): `inst` holds eight floats an instance, `runs` says which are of which
   * model. layer: 8 a vehicle, 9 an event's object. */
  protected drawModels(view: View, inst: WebGLBuffer, runs: ModelRun[], layer: number, eps: number, tilt: WebGLBuffer | null = null) {
    const gl = this.gl, mesh = this.mesh;
    if (!mesh || !runs.length) return;
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.gbuf.fb);
    gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.depthMask(true);
    gl.disable(gl.BLEND);
    const p = this.progModel;
    gl.useProgram(p.p);
    this.setView(p, view); this.setCam(p);
    p.f("uEps", eps);
    p.f("uLayer", layer);
    p.f("uClock", this.clock);
    const loc = (n: string) => gl.getAttribLocation(p.p, n);
    const aPos = loc("aPos"), aNrm = loc("aNrm"), aCol = loc("aCol"), aInst = loc("aInst"), aTint = loc("aTint"), aTilt = loc("aTilt");
    gl.bindBuffer(gl.ARRAY_BUFFER, mesh.buf);
    for (const [a, size, off] of [[aPos, 3, 0], [aNrm, 3, 12], [aCol, 4, 24]] as const) {
      gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, size, gl.FLOAT, false, 40, off); gl.vertexAttribDivisor(a, 0);
    }
    gl.bindBuffer(gl.ARRAY_BUFFER, inst);
    for (const a of [aInst, aTint]) { gl.enableVertexAttribArray(a); gl.vertexAttribDivisor(a, 1); }
    // a vehicle's rise along its heading, an instance's one float in `tilt`; a thing that stands has none
    if (aTilt >= 0) {
      if (tilt) { gl.enableVertexAttribArray(aTilt); gl.vertexAttribDivisor(aTilt, 1); }
      else { gl.disableVertexAttribArray(aTilt); gl.vertexAttrib1f(aTilt, 0); }
    }
    for (const [m, first, count] of runs) {
      if (m < 0 || m >= mesh.first.length || !count) continue;
      gl.vertexAttribPointer(aInst, 4, gl.FLOAT, false, 32, first * 32);
      gl.vertexAttribPointer(aTint, 4, gl.FLOAT, false, 32, first * 32 + 16);
      if (tilt && aTilt >= 0) {
        gl.bindBuffer(gl.ARRAY_BUFFER, tilt);
        gl.vertexAttribPointer(aTilt, 1, gl.FLOAT, false, 4, first * 4);
        gl.bindBuffer(gl.ARRAY_BUFFER, inst);
      }
      const T = this.modelTurns[m];
      if (T) {
        gl.uniform4fv(gl.getUniformLocation(p.p, "uTurnP"), T.P); gl.uniform4fv(gl.getUniformLocation(p.p, "uTurnA"), T.A);
        gl.uniform4fv(gl.getUniformLocation(p.p, "uTurnQ"), T.Q);
      }
      gl.drawArraysInstanced(gl.TRIANGLES, mesh.first[m], mesh.count[m], count);
    }
    for (const a of [aInst, aTint]) { gl.vertexAttribDivisor(a, 0); gl.disableVertexAttribArray(a); }
    if (tilt && aTilt >= 0) { gl.vertexAttribDivisor(aTilt, 0); gl.disableVertexAttribArray(aTilt); }
    for (const a of [aNrm, aCol]) gl.disableVertexAttribArray(a);
  }

  /** The shadow pass (SHADOW_FS), on the G-buffer as the tiles left it. Returns the light whose shadows the target
   *  now holds (1 the sun, 2 the moon, 0 none: the light pass then marches itself). */
  protected shadowPass(view: View, st: LightState): number {
    const gl = this.gl, sh = this.sh, p = this.progShadow;
    this.settling = false;
    if (!sh || !p || st.debug === 1 || st.debug === 2 || st.debug === 4 || st.debug === 5) return 0;
    if (st.off.has("light") && st.debug !== 3) return 0;
    const g = grade(this.cfg, st.el);
    const of = st.el > 0 ? 1 : g.moon > 0 ? 2 : 0;
    const dir = castDir(of === 1 ? st.sun : g.moonDir, this.cfg.march.min_cast_el_deg ?? 0);
    // what a kept value depends on besides the surface it is on
    const key = JSON.stringify([this.shadowVersion, of, dir, this.sources(st), this.zTop, this.cfg.march,
      this.objects ? this.objects.key : "", this.lampThings && !st.off.has("lamps") ? this.lampThings.key : "", this.parked ? this.parked.key : ""]);
    const now = performance.now();
    let keep = 0, sx = 0, sy = 0;
    if (this.keepShadows && sh.view && sh.key === key) {
      const dx = (view.cx - sh.view.cx) * view.scale, dy = (view.cy - sh.view.cy) * view.scale;
      sx = Math.round(dx); sy = Math.round(dy);
      keep = view.scale === sh.view.scale && Math.abs(dx - sx) < 0.01 && Math.abs(dy - sy) < 0.01 ? 1 : 2;
    }
    const turned = this.turned();
    if (keep && turned) keep = 3;
    if (turned || !sh.view || view.cx !== sh.view.cx || view.cy !== sh.view.cy || view.scale !== sh.view.scale) sh.moved = now;
    if (keep >= 2) sh.exact = false;
    // at rest, values read from near by are replaced by the march's own, once
    if (keep === 1 && !sh.exact && now - sh.moved >= REST_MS) keep = 0;
    if (keep === 0) sh.exact = true;
    this.settling = !sh.exact;
    const to = 1 - sh.cur;
    gl.bindFramebuffer(gl.FRAMEBUFFER, sh.fb[to]);
    gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
    gl.disable(gl.DEPTH_TEST);
    gl.depthMask(false);
    gl.useProgram(p.p);
    this.setView(p, view); this.setCam(p);
    this.bindQuad(p);
    [this.gbuf.normal, this.gbuf.depth, sh.depth[sh.cur], sh.cast[sh.cur]].forEach((x, i) => {
      gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, x); p.i(["uNormal", "uDepth", "uPrevDepth", "uPrevCast"][i], i);
    });
    this.setMarch(p, 4, st);
    p.f("uLight", dir[0], dir[1], dir[2], of ? 1 : 0);
    p.i("uKeep", keep);
    p.i("uShift", sx, -sy);                    // the frame's y runs up, the map's down
    if (sh.view) p.f("uPrevView", sh.view.cx, sh.view.cy, sh.view.scale);
    // the same surface or the one beside it: within sixteen pixels' worth of depth (1 m at one map pixel to two of the
    // screen). Trees and steep roofs differ by that much from pixel to pixel; tighter, and they are marched again
    // every frame of a zoom (measured: 15 ms a frame at 4, 9 ms at 16, on 2880 x 1800)
    p.f("uTol", keep >= 2 ? (1600 * this.idx.camera.mpp / view.scale) / (this.idx.depth_cm[1] - this.idx.depth_cm[0]) : this.sameDepth());
    this.setTurned(p);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    sh.cur = to;
    sh.view = { ...view };
    sh.key = key;
    this.stats.shadowKeep = keep;
    return of;
  }

  /** For a wanted tile, the loaded tile to draw and the part of it: itself, or a coarser one while it loads. The
   *  tile itself is asked for, and one stand-in STAND_IN zooms coarser (64 times fewer pixels: a few tiles cover the
   *  view, and they are loaded first); the zooms between and beyond are used if they are there, not asked for (asked
   *  for at every zoom, a first view loaded half as many tiles again as it shows). */
  protected find(layer: string, z: number, tx: number, ty: number, minD = 0): [TileTex, number, number, number] | null {
    const stand = Math.min(STAND_IN, this.idx.levels - z);
    for (let d = minD; z + d <= this.idx.levels; d++) {
      const ax = tx >> d, ay = ty >> d;
      const t = this.tile(layer, z + d, `${ax}_${ay}`, d === 0 || d === stand);
      if (t === null) { if (d === 0) return null; continue; }
      if (t) {
        const k = 1 / 2 ** d;
        return [t, (tx - (ax << d)) * k, (ty - (ay << d)) * k, k];
      }
    }
    return null;
  }

  /** The depth reference of a texture tile (row ty at zoom z): sy of its row 0 centre and the step per row. */
  syRef(z: number, ty: number): [number, number] {
    const c = this.idx.camera, k = levelScale(this.idx, z);
    return [c.frame.sy1 - (ty * 512 + 0.5) * k * c.mpp, -k * c.mpp];
  }

  /** 1. G-pass: the map itself, as it stands, into the G-buffer (here from the tiles). */
  protected drawMap(view: View, st: LightState, cuts: Cut[]) {
    const gl = this.gl;
    const z = this.level(view);
    const size = 512 * levelScale(this.idx, z);
    const tiles = this.visibleTiles(view, z);
    // ------------------------------------------------------------ 1. G-pass
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.gbuf.fb);
    gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
    gl.viewport(0, 0, this.W, this.H);
    gl.clearColor(0, 0, 0, 0);
    gl.clearDepth(1);
    gl.disable(gl.BLEND);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.depthMask(true);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    this.stats.tilesDrawn = 0; this.stats.tilesMissing = 0;
    const pal = this.idx.palette;
    const paper = pal.ink.paper.rgb.map((v) => v / 255);
    // one merged set while every colour layer is on (tiles-hosting.md "The merged set")
    const far = this.useFar(z, st.off, cuts.length);
    // layers 1 + 2
    const gOn = !st.off.has("ground"), rOn = !st.off.has("relief");
    if ((gOn || rOn) && !far) {
      const p = this.progGround;
      gl.useProgram(p.p);
      this.setView(p, view);
      p.f("uDepthRangeT", this.idx.depth_cm[0], this.idx.depth_cm[1]);
      p.f("uPaper", paper[0], paper[1], paper[2]);
      this.bindQuad(p);
      const names = ["uGC", "uGG", "uGK", "uRC", "uRG", "uRK"];
      names.forEach((n, i) => p.i(n, i));
      for (const [tx, ty] of tiles) {
        const g = gOn ? this.find("ground", z, tx, ty) : null;
        const r = rOn ? this.find("relief", z, tx, ty) : null;
        if (!g && !r) continue;
        // both must show the same part of a tile: while one is still loading, both come from the coarser level
        let gg = g, rr = r;
        if (g && r && g[3] !== r[3]) {
          const d = Math.round(Math.log2(1 / Math.min(g[3], r[3])));
          gg = this.find("ground", z, tx, ty, d); rr = this.find("relief", z, tx, ty, d);
          if (gg && rr && gg[3] !== rr[3]) rr = null;
        }
        const A = (gg ?? rr)!;
        p.f("uSub", A[1], A[2], A[3], A[3]);
        { const d = Math.round(Math.log2(1 / A[3])); p.f("uSyRef", ...this.syRef(z + d, ty >> d)); }
        p.f("uTile", tx * size, ty * size, size);
        const bind = (unit: number, t?: WebGLTexture) => { gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, t ?? null); };
        if (gg) { bind(0, gg[0].c); bind(1, gg[0].g); bind(2, gg[0].k); p.f("uGDmin", gg[0].dmin); }
        if (rr) { bind(3, rr[0].c); bind(4, rr[0].g); bind(5, rr[0].k); p.f("uRDmin", rr[0].dmin); }
        p.f("uGOn", gg ? 1 : 0); p.f("uROn", rr ? 1 : 0);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        this.stats.tilesDrawn++;
      }
    }
    // layers 3 - 7
    {
      const p = this.progLayer;
      gl.useProgram(p.p);
      this.setView(p, view);
      p.f("uDepthRangeT", this.idx.depth_cm[0], this.idx.depth_cm[1]);
      this.bindQuad(p);
      p.i("uC", 0); p.i("uG", 1); p.i("uK", 2);
      const drawTile = (q: Prog, tx: number, ty: number, f: [TileTex, number, number, number]) => {
        const [t, sx, sy, k] = f;
        if (k < 1) this.stats.tilesMissing++;
        q.f("uSub", sx, sy, k, k);
        { const d = Math.round(Math.log2(1 / k)); q.f("uSyRef", ...this.syRef(z + d, ty >> d)); }
        q.f("uTile", tx * size, ty * size, size);
        q.f("uDmin", t.dmin);
        q.f("uHasK", t.k ? 1 : 0);
        gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, t.c ?? null);
        gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, t.g ?? null);
        gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, t.k ?? null);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        this.stats.tilesDrawn++;
      };
      for (const L of far ? ["far"] : DRAW_ORDER) {
        if (st.off.has(L)) continue;
        p.f("uLayer", LAYER_ID[L] ?? 0);
        p.f("uKStep", this.idx.layers.far?.k_step ?? 16);
        const under: [number, number][] = [];          // layer 5's tiles that a cutaway meets
        for (const [tx, ty] of tiles) {
          if (L === "buildings" && cuts.some((c) => tileMeets(c.lm.bbox_px, z, tx, ty))) { under.push([tx, ty]); continue; }
          const f = this.find(L, z, tx, ty);
          if (f) drawTile(p, tx, ty, f);
        }
        if (!under.length) continue;
        // layer 5 there without the replaced buildings' pixels (while an id tile loads, the tile is drawn whole)
        const q = this.cutProg!.layer;
        gl.useProgram(q.p);
        this.setView(q, view);
        q.f("uDepthRangeT", this.idx.depth_cm[0], this.idx.depth_cm[1]);
        this.bindQuad(q);
        q.i("uC", 0); q.i("uG", 1); q.i("uK", 2); q.i("uI", 3);
        q.f("uLayer", LAYER_ID.buildings);
        const ids = new Float32Array(CUT_IDS).fill(-1);
        ids.set(cuts.flatMap((c) => c.lm.replaces_index));
        gl.uniform1fv(q.u("uCutIdx"), ids);
        for (const [tx, ty] of under) {
          const f = this.find(L, z, tx, ty);
          if (!f) continue;
          const d = Math.round(Math.log2(1 / f[3]));
          const it = this.idTile(z + d, `${tx >> d}_${ty >> d}`);
          q.i("uCutN", it ? cuts.reduce((a, c) => a + c.lm.replaces_index.length, 0) : 0);
          gl.activeTexture(gl.TEXTURE3); gl.bindTexture(gl.TEXTURE_2D, it ?? null);
          drawTile(q, tx, ty, f);
        }
        // the cutaways' own tiles, as layer 5
        gl.useProgram(p.p);
        this.bindQuad(p);
        for (const c of cuts) for (const [tx, ty] of under) {
          if (!tileMeets(c.lm.bbox_px, z, tx, ty)) continue;
          const f = this.find(`cutaways/${c.key}`, z, tx, ty);
          if (f) drawTile(p, tx, ty, f);
        }
      }
    }
  }

  render(view: View, st: LightState, veh: VehicleInstances | null) {
    const gl = this.gl, cfg = this.cfg;
    this.bare = !!st.bare && this.hasBare() && !st.off.has("bare");
    this.clock = st.clock ?? 0;
    this.frameNo++;
    this.upload();
    const pal = this.idx.palette;
    const paper = pal.ink.paper.rgb.map((v) => v / 255);
    const cuts = this.cutsOn(st);
    this.drawMap(view, st, cuts);
    // the events' objects (layer 13): part of the map, so drawn before its shadows are taken (and, in the tunnel
    // view, faded with the rest of the city)
    if (this.objects && this.mesh)
      this.drawModels(view, this.objects.buf, this.objects.runs, 9, 0);
    if (this.parked && this.mesh) this.drawModels(view, this.parked.buf, this.parked.runs, 9, 0);
    // the street lamps: things that stand in the street (layer 10), part of the map as an event's objects are
    this.nearLamps(view);
    if (this.lampThings && this.mesh && !st.off.has("lamps"))
      this.drawModels(view, this.lampThings.buf, this.lampThings.runs, 9, 0);
    // ------------------------------------------------------------ 2. shadows, of the map without the vehicles
    const shadowOf = this.shadowPass(view, st);
    // vehicles (layer 12) as their models, depth-tested per pixel
    if (veh && veh.count && veh.model && veh.tint && this.mesh && !st.off.has("vehicles")) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.gbuf.fb);
      gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
      // the instances in runs of one model each
      const nm = this.mesh.first.length, n = Math.min(veh.count, this.modelScratch.length / 8, this.tiltScratch.length);
      const at = new Int32Array(nm + 1);
      for (let i = 0; i < n; i++) at[Math.min(veh.model[i], nm - 1) + 1]++;
      for (let m = 0; m < nm; m++) at[m + 1] += at[m];
      const runs: ModelRun[] = [];
      for (let m = 0; m < nm; m++) if (at[m + 1] > at[m]) runs.push([m, at[m], at[m + 1] - at[m]]);
      const to = at.slice(0, nm), out = this.modelScratch;
      for (let i = 0; i < n; i++) {
        const o = to[Math.min(veh.model[i], nm - 1)]++ * 8;
        out.set(veh.inst.subarray(i * 4, i * 4 + 4), o);
        out.set(veh.tint.subarray(i * 4, i * 4 + 4), o + 4);
        this.tiltScratch[o / 8] = veh.tilt ? veh.tilt[i] : 0;
      }
      gl.bindBuffer(gl.ARRAY_BUFFER, this.tiltBuf);
      gl.bufferData(gl.ARRAY_BUFFER, this.tiltScratch.subarray(0, n), gl.DYNAMIC_DRAW);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.modelInst);
      gl.bufferData(gl.ARRAY_BUFFER, out.subarray(0, n * 8), gl.DYNAMIC_DRAW);
      this.drawModels(view, this.modelInst, runs, 8, cfg.vehicles.depth_eps_m as number, this.tiltBuf);
    } else
    // ... or, from a release without models, as boxes
    if (veh && veh.count && !st.off.has("vehicles")) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.gbuf.fb);
      gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LEQUAL);
      gl.depthMask(true);
      const p = this.progVeh;
      gl.useProgram(p.p);
      this.setView(p, view); this.setCam(p);
      p.f("uEps", (cfg.vehicles.depth_eps_m as number));
      gl.uniform3fv(p.u("uColours"), VEH_COLOURS);
      const aPos = gl.getAttribLocation(p.p, "aPos"), aNrm = gl.getAttribLocation(p.p, "aNrm");
      const aInst = gl.getAttribLocation(p.p, "aInst"), aSize = gl.getAttribLocation(p.p, "aSize");
      gl.bindBuffer(gl.ARRAY_BUFFER, this.cube.buf);
      gl.enableVertexAttribArray(aPos); gl.vertexAttribPointer(aPos, 3, gl.FLOAT, false, 24, 0); gl.vertexAttribDivisor(aPos, 0);
      gl.enableVertexAttribArray(aNrm); gl.vertexAttribPointer(aNrm, 3, gl.FLOAT, false, 24, 12); gl.vertexAttribDivisor(aNrm, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.vehBuf);
      gl.bufferData(gl.ARRAY_BUFFER, veh.inst.subarray(0, veh.count * 4), gl.DYNAMIC_DRAW);
      gl.enableVertexAttribArray(aInst); gl.vertexAttribPointer(aInst, 4, gl.FLOAT, false, 0, 0); gl.vertexAttribDivisor(aInst, 1);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.vehSize);
      gl.bufferData(gl.ARRAY_BUFFER, veh.size.subarray(0, veh.count * 4), gl.DYNAMIC_DRAW);
      gl.enableVertexAttribArray(aSize); gl.vertexAttribPointer(aSize, 4, gl.FLOAT, false, 0, 0); gl.vertexAttribDivisor(aSize, 1);
      const aTilt = this.tilts(p, veh.tilt ? veh.tilt.subarray(0, veh.count) : null);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, this.cube.n, veh.count);
      for (const a of [aInst, aSize, aTilt]) if (a >= 0) { gl.vertexAttribDivisor(a, 0); gl.disableVertexAttribArray(a); }
      gl.disableVertexAttribArray(aNrm);
    }
    // ------------------------------------------------------------ 2a. the shadows of what moves and of the day's objects
    const dynOn = st.debug === 0 && this.castPass(view, st, veh && !st.off.has("vehicles") ? veh : null);
    // the art style, unless a switch or a check asks for the plain look (style.ts)
    const styled = this.styleOn(st), day = dayShare(st.el);
    if (styled) this.windowMask(view, st);
    // ------------------------------------------------------------ 2. light
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.litbuf.fb);
    gl.drawBuffers([gl.COLOR_ATTACHMENT0]);
    gl.disable(gl.DEPTH_TEST);
    gl.depthMask(false);
    {
      // a cutaway on: its opening is lit by the sky only (the same pass with one more rule; off, the plain pass)
      const skyLit = cuts.length > 0 && !st.off.has("cutlight");
      const p = styled ? (skyLit ? this.cutProg!.style : this.sty.light) : skyLit ? this.cutProg!.light : this.progLight;
      gl.useProgram(p.p);
      this.setView(p, view); this.setCam(p);
      this.bindQuad(p);
      const tex = [this.gbuf.albedo, this.gbuf.normal, this.gbuf.depth, this.sh ? this.sh.cast[this.sh.cur] : null];
      ["uAlbedo", "uNormal", "uDepth", "uShadow"].forEach((n, i) => {
        gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, tex[i]); p.i(n, i);
      });
      this.setMarch(p, 4, st);
      if (styled) {
        gl.activeTexture(gl.TEXTURE0 + 14); gl.bindTexture(gl.TEXTURE_2D, this.stybuf!.mask); p.i("uWinMask", 14);
        p.f("uPlain", this.plainFronts(view) ? 1 : 0);
        p.f("uDay", day);
      }
      gl.activeTexture(gl.TEXTURE0 + 12); gl.bindTexture(gl.TEXTURE_2D, this.dyn ? this.dyn.tex : null); p.i("uDyn", 12);
      p.f("uDynOn", dynOn ? 1 : 0);
      {
        const F = this.idx.flow, W = cfg.water, on = !!this.flow && !!F && !!W && st.water !== undefined && !st.off.has("flow");
        gl.activeTexture(gl.TEXTURE0 + 13); gl.bindTexture(gl.TEXTURE_2D, on ? this.flow : null); p.i("uFlow", 13);
        if (on) {
          const o = this.idx.camera.origin_en;
          p.f("uFlowBox", F!.e0 - o[0], F!.n0 - o[1], 1 / (F!.width * F!.step), 1 / (F!.height * F!.step));
          p.f("uWater", st.water!, W!.speed_m_s, W!.streak_s, 1);
          p.f("uWaterLook", W!.streak_m[0], W!.streak_m[1], W!.light, W!.dark);
          p.f("uWaterMore", W!.white, W!.still, W!.gone_px_m[0], W!.gone_px_m[1]);
        } else p.f("uWater", 0, 0, 1, 0);
      }
      {
        // the trees in the wind: a breeze at the least, the weather's wind above it (weather.ts); sways of about
        // WIND_SWAY_M a crown's edge, as screen pixels, at most WIND_SWAY_MAX_PX
        const w = st.off.has("weather") ? null : st.weather;
        const v = Math.max(1.5, w ? Math.hypot(w.wind[0], w.wind[1]) : 0);
        const strength = Math.min(1, v / 8);
        const pxPerM = view.scale / this.idx.camera.mpp;
        const on = st.water !== undefined && !st.off.has("wind") && !st.off.has("trees");
        p.f("uWind", Math.min(WIND_SWAY_MAX_PX, WIND_SWAY_M * strength * pxPerM), st.water ?? 0, strength, on ? 1 : 0);
      }
      p.i("uShadowOf", shadowOf);
      p.f("uSun", st.sun[0], st.sun[1], st.sun[2], st.el);
      const lightOn = !st.off.has("light");
      p.f("uLightK", cfg.sun.wrap, cfg.sun.ambient, cfg.sun.direct, 0);
      const g = grade(cfg, st.el);
      if (skyLit) {
        p.i("uOpenMask", this.idx.cutaways!.opening_k.reduce((m, k) => m | (1 << k), 0));
        p.f("uOpen", g.open[0] * cfg.sun.ambient, g.open[1] * cfg.sun.ambient, g.open[2] * cfg.sun.ambient);
      }
      p.f("uSunTint", ...g.sun);
      p.f("uAmbTint", ...g.amb);
      p.f("uMoon", ...g.moonDir, g.moon);
      {                                        // the fill comes from the sky opposite the sun
        const h = Math.hypot(st.sun[0], st.sun[1]) || 1, fe = (cfg.grade.golden_fill_el_deg * Math.PI) / 180;
        p.f("uFill", (-st.sun[0] / h) * Math.cos(fe), (-st.sun[1] / h) * Math.cos(fe), Math.sin(fe), g.fill);
        p.f("uFillTint", ...(cfg.grade.golden_fill_tint as [number, number, number]));
      }
      p.f("uMoonTint", ...(cfg.grade.moon_tint as [number, number, number]), cfg.grade.moon_shadow);
      p.f("uSoft", g.soft, cfg.grade.shadow_soft_m[0], cfg.grade.shadow_soft_m[1], g.desat);
      p.f("uShade", ...(cfg.sun.shade as [number, number, number]));
      p.f("uWallShade", ...(cfg.sun.wall_shade as [number, number, number]));
      p.f("uToon", cfg.sun.toon.bands[0], cfg.sun.toon.bands[1], cfg.sun.toon.mid, cfg.sun.toon.floor);
      p.f("uToonEdge", cfg.sun.toon.ground_edge ?? 0, ...(cfg.sun.toon.ground_lying ?? [0.5, 0.8]));
      p.f("uPale", cfg.sun.toon.pale);
      p.f("uLightOn", lightOn ? 1 : 0);
      {
        const w = st.off.has("weather") ? null : st.weather;
        const day = Math.min(1, Math.max(0, (st.el + 6) / 16));
        p.f("uWeather", w?.cloud ?? 0, Math.min(1, (w?.rain ?? 0) * 1.3), w?.fog ?? 0, day);
      }
      const seasonsOn = !st.off.has("seasons");
      const s = cfg.seasons[seasonsOn ? st.season : "summer"];
      p.f("uSeasonTree", s.tree[0], s.tree[1], s.tree[2]);
      p.f("uSeasonGreen", s.green[0], s.green[1], s.green[2]);
      p.f("uSeasonSat", s.sat);
      // (the winter's brown is for crowns that stand in for bare ones; with the bare trees drawn, what has a crown is a conifer)
      p.f("uWinter", seasonsOn && st.season === "winter" && !this.bare ? 1 : 0);
      p.f("uTwinkle", cfg.night.lights?.twinkle?.[0] ?? 1, cfg.night.lights?.twinkle?.[1] ?? 0, this.clock);
      p.f("uBare", this.bare ? 1 : 0, cfg.seasons.snow_on_models ?? 1, cfg.seasons.snow_on_ways ?? 1);
      p.f("uSnow", seasonsOn && st.snow ? 1 : 0);
      p.f("uSnowCos", cfg.seasons.snow_cos);
      {                                        // the paper round the map: at night in the style it is dark
        const q = styled ? paper.map((v, i) => v * day + (INKS.nightInk[i] * 1.6 / 255) * (1 - day)) : paper;
        p.f("uPaper", q[0], q[1], q[2]);
      }
      const tr = pal.trees.trunk.rgb.map((v) => v / 255);
      p.f("uTrunk", tr[0], tr[1], tr[2]);
      p.i("uDebug", st.debug);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }
    // ------------------------------------------------------------ 3. night lights, depth-tested against the G-buffer
    const night = nightFactor(cfg, st.el);
    if (night > 0 && !st.off.has("night") && !st.off.has("light") && st.debug === 0) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.litbuf.fbDepth);
      gl.drawBuffers([gl.COLOR_ATTACHMENT0]);
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LEQUAL);
      gl.depthMask(false);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE);
      const warm = pal.buildings.window_lit.rgb.map((v) => v / 255);
      if (this.winBuf && !st.off.has("buildings")) {
        const p = cuts.length ? this.cutProg!.win : this.progWin;
        gl.useProgram(p.p);
        if (cuts.length) {
          const o = this.idx.camera.origin_en;
          const slice = new Float32Array(CUT_MAX * 4), half = new Float32Array(CUT_MAX * 18);
          let n = 0;
          for (const { lm } of cuts) for (const b of lm.replaces_index) {
            if (n >= CUT_MAX) break;
            slice.set([b, lm.floor_z, 0, 0], n * 4);
            const h = sliceHalfPlanes(lm, o).slice(0, 6);
            for (let j = 0; j < 6; j++) half.set(h[j] ?? [0, 0, -1], n * 18 + j * 3);       // 0 > -1: no bound
            n++;
          }
          p.i("uCutN", n);
          gl.uniform4fv(p.u("uCutSlice"), slice);
          gl.uniform3fv(p.u("uCutHalf"), half);
        }
        this.setView(p, view); this.setCam(p);
        p.f("uEps", this.windowEps(view));
        const share = litShare(cfg, st.hour, styled ? STYLE_LIT : 1);
        p.f("uLit", share.homes, share.shops, 7.0, st.hour);
        p.f("uWarm", warm[0], warm[1], warm[2]);
        p.f("uNight", night * cfg.night.window_gain);
        p.f("uHalo", cfg.night.window_halo * (styled ? 0.45 : 1));
        p.f("uChurch", cfg.night.church_glow ?? 0);
        p.f("uChurchOnly", styled ? 1 : 0);
        p.f("uChurchWarm", cfg.night.church_warm ?? 0);
        gl.uniform3fv(p.u("uStained"), new Float32Array(["stained_blue", "stained_red", "stained_amber", "stained_green"]
          .flatMap((n) => (pal.buildings[n]?.rgb ?? [0, 0, 0]).map((v) => v / 255))));
        const a = this.bindQuad(p);
        void a;
        const attrs = this.bindWindows(p);
        p.f("uGrow", cfg.night.window_halo_grow);          // the halo round each lit window, then the window
        gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, this.winCount);
        p.f("uGrow", 0);
        gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, this.winCount);
        for (const x of attrs) { gl.vertexAttribDivisor(x, 0); gl.disableVertexAttribArray(x); }
      }
      if (this.lampBuf) {
        const p = this.progLamp;
        gl.useProgram(p.p);
        this.setView(p, view); this.setCam(p);
        p.f("uEps", cfg.night.depth_eps_m);
        p.f("uRadius", Math.max(4, cfg.night.lamp_radius_px * Math.min(1, view.scale * 2)));
        p.f("uWarm", warm[0], warm[1] * 0.92, warm[2] * 0.75);
        p.f("uNight", night * cfg.night.lamp_gain);
        this.bindQuad(p);
        const aP = gl.getAttribLocation(p.p, "aP");
        gl.bindBuffer(gl.ARRAY_BUFFER, this.lampBuf);
        gl.enableVertexAttribArray(aP); gl.vertexAttribPointer(aP, 3, gl.FLOAT, false, 0, 0); gl.vertexAttribDivisor(aP, 1);
        gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, this.lampCount);
        gl.vertexAttribDivisor(aP, 0); gl.disableVertexAttribArray(aP);
      }
      gl.disable(gl.BLEND);
      gl.disable(gl.DEPTH_TEST);
    }
    // ------------------------------------------------------------ 3b. the lamps' light on what is round them
    const dusk = cfg.night.lights ? duskFactor(cfg.night.lights, st.el) : 0;
    if (dusk > 0 && !st.off.has("night") && !st.off.has("light") && !st.off.has("lamplight") && st.debug === 0) {
      this.offLamps = st.off.has("lamps");
      const n = this.lights(view, veh && !st.off.has("vehicles") ? veh : null, st.hour * 3600 + performance.now() / 1000);
      if (n) {
        gl.bindFramebuffer(gl.FRAMEBUFFER, this.litbuf.fb);
        gl.drawBuffers([gl.COLOR_ATTACHMENT0]);
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.ONE, gl.ONE);
        const p = this.progLights;
        gl.useProgram(p.p);
        this.setView(p, view); this.setCam(p);
        p.f("uNight", dusk);
        p.f("uBands", cfg.night.lights!.bands, styled ? 0 : cfg.night.lights!.banded, cfg.night.lights!.lift);
        [this.gbuf.albedo, this.gbuf.normal, this.gbuf.depth].forEach((t, i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t); });
        p.i("uAlbedo", 0); p.i("uNormal", 1); p.i("uDepth", 2);
        this.bindQuad(p);
        this.lightBuf ??= gl.createBuffer()!;
        gl.bindBuffer(gl.ARRAY_BUFFER, this.lightBuf);
        gl.bufferData(gl.ARRAY_BUFFER, this.lightData.subarray(0, n * 12), gl.DYNAMIC_DRAW);
        const at = ["aA", "aB", "aC"].map((name) => gl.getAttribLocation(p.p, name));
        at.forEach((a, i) => { gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 4, gl.FLOAT, false, 48, i * 16); gl.vertexAttribDivisor(a, 1); });
        gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, n);
        for (const a of at) { gl.vertexAttribDivisor(a, 0); gl.disableVertexAttribArray(a); }
        gl.disable(gl.BLEND);
      }
    }
    // ------------------------------------------------------------ 3c. an event's points of light
    if (this.sparks && !st.off.has("night") && !st.off.has("light") && !st.off.has("events") && st.debug === 0) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.litbuf.fbDepth);
      gl.drawBuffers([gl.COLOR_ATTACHMENT0]);
      gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL); gl.depthMask(false);
      gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      const p = this.progSpark;
      gl.useProgram(p.p);
      this.setView(p, view); this.setCam(p);
      p.f("uEps", cfg.night.depth_eps_m);
      p.f("uNight", dusk);
      this.bindQuad(p);
      this.sparkBuf ??= gl.createBuffer()!;
      gl.bindBuffer(gl.ARRAY_BUFFER, this.sparkBuf);
      gl.bufferData(gl.ARRAY_BUFFER, this.sparks.data.subarray(0, this.sparks.n * 8), gl.DYNAMIC_DRAW);
      const at = ["aA", "aB"].map((name) => gl.getAttribLocation(p.p, name));
      at.forEach((a, i) => { gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 4, gl.FLOAT, false, 32, i * 16); gl.vertexAttribDivisor(a, 1); });
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, this.sparks.n);
      for (const a of at) { gl.vertexAttribDivisor(a, 0); gl.disableVertexAttribArray(a); }
      gl.disable(gl.BLEND); gl.disable(gl.DEPTH_TEST);
    }
    // ------------------------------------------------------------ 4. look, to the canvas
    // (tunnel view on: faded, into the tunnel pass's target; a city debug frame is shown as it is)
    const xray = !!st.xray && this.xr !== null && st.debug === 0;
    const print = styled && !xray;
    const xdebug = this.xr !== null && (st.debug === DEBUG_XID || st.debug === DEBUG_XDEPTH);
    if (print) this.stylePass(view, st, day);
    gl.bindFramebuffer(gl.FRAMEBUFFER, xray ? this.xbuf!.fb : null);
    if (!print) {
      const p = xray ? this.xr!.look : this.progLook;
      gl.useProgram(p.p);
      if (xray) p.f("uFade", ...(pal.tunnel.ground.rgb.map((v) => v / 255) as [number, number, number]), cfg.xray!.opacity);
      this.setCam(p);
      this.bindQuad(p);
      const tex = [this.litbuf.color, this.gbuf.normal, this.gbuf.depth, this.gbuf.albedo];
      ["uLit", "uNormal", "uDepth", "uAlbedo"].forEach((n, i) => {
        gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, tex[i]); p.i(n, i);
      });
      const lk = cfg.look;
      p.f("uLook", lk.sat_max, lk.lum_min, lk.lum_max, lk.ink_depth_m);
      p.f("uInkCos", lk.ink_normal_cos);
      p.f("uLimbInk", this.bare ? (lk.limb_ink ?? 0) : 0);
      p.f("uInkMin", this.pixelStep(view));
      // the ink darkens with the light (one colour per frame, so the pass stays a fixed transform)
      const inkScale = 1 - 0.6 * nightFactor(cfg, st.el);
      const ink = pal.ink.outline.rgb.map((v) => (v / 255) * inkScale);
      p.f("uInk", ink[0], ink[1], ink[2]);
      // the outline is bold close up and thins as the view zooms out, so small buildings are not all line
      p.i("uInkPx", view.scale >= lk.ink_wide_scale[1] ? 2 : 1, view.scale >= lk.ink_wide_scale[0] ? 1 : 0);
      p.f("uLookOn", st.off.has("look") ? 0 : 1);
      {
        const w = st.off.has("weather") ? null : st.weather, W = cfg.weather;
        this.setView(p, view);
        p.f("uFog", w?.fog ?? 0, Math.min(1, Math.max(0, (st.el + 6) / 16)), W?.fog_low_m ?? 250, W?.fog_high_m ?? 300);
        p.f("uFogGrey", W?.fog_day ?? 0.84, W?.fog_night ?? 0.14);
      }
      p.i("uDebug", st.debug);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }
    // ------------------------------------------------------------ 4b. what falls: rain, snow, a storm's flash
    const w = st.off.has("weather") ? null : st.weather;
    if (w && (w.rain > 0 || w.snowfall > 0) && !xray && st.debug === 0) {
      gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      const p = this.progPrecip;
      gl.useProgram(p.p);
      this.bindQuad(p);
      const t = st.weatherClock ?? 0;
      // a storm flashes now and then: twice in quick succession, every eleven seconds or so
      const ph = t % 11.3, flash = w.kind === "storm" && st.weatherClock !== undefined ? Math.max(0, 1 - Math.abs(ph - 0.1) / 0.08, 0.7 * (1 - Math.abs(ph - 0.35) / 0.1)) : 0;
      const art = Math.max(1, Math.round(view.scale >= 2 ? view.scale / 2 : 1));
      p.f("uPrecip", w.rain, w.snowfall, t, art);
      const wind = turnIn(w.wind[0], w.wind[1], this.heading);      // the wind as heading 0's screen has it
      p.f("uWindS", (wind[0] - wind[1]) * 40, 1 - 0.55 * nightFactor(cfg, st.el), flash, 0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.disable(gl.BLEND);
    }
    // ------------------------------------------------------------ 5. tunnel view
    if (xray || xdebug) this.tunnelPass(view, st, veh);
    this.evict();
  }

  zTop = 1e9;
}

export { grade, litShare, nightFactor };
