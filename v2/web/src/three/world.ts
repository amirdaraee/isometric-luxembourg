// The map as geometry, drawn by three.js (v2/docs/specs/three-viewer.md). It takes the place of today's tiles in the
// compositor's G-pass and of nothing after it: shadows, light, night, weather, style and the tunnel view are the
// compositor's own passes, on buffers of the same meaning. three.js holds the scene, the camera, the textures and the
// G-pass's target; the two share one WebGL context, and each finds it as it expects it (hand, take).
import { CROPS, PHASES, table } from "../crops.ts";
import { placesOpen } from "./extras.ts";
import { GLASS_W, glassTable, type GlassRow } from "./glass.ts";
import { rows, type Columns } from "./lean.ts";
import { KEPT_AREAS, roomy, small } from "./quality.ts";
import { FAR_M, NEAR_M, SIDE, squareOf, waiting, waits } from "./standin.ts";
import * as THREE from "three";
import type { ReleaseIndex } from "../data.ts";
import { fetchBin, fetchBlock, fetchDeflated, fetchImage, fetchJSON } from "../data.ts";
import { TUFT_BYTES, VERTEX_BYTES, type Tris, type Tufts } from "./unblock.ts";
import type { CutLandmark } from "../cutaways.ts";
import { Compositor, type Cut, LAYER_ID, type LightState, type Prog, type View } from "../gl/compositor.ts";
import { CAM_GLSL, FULL_VS, SHADOW_FS } from "../gl/shaders.ts";
import { FOCUS_FS, FOCUS_VS } from "../gl/style.ts";
import { getTilt, headingCS, project, setTilt, tiltSC, unproject } from "../heading.ts";
import { retryWaitMs, Stale, type Rank } from "../loadq.ts";
import type { TunnelsData } from "../tunnels.ts";
import { axes, boxOnMap, clampTilt, depthRange, groundBox, squaresIn, type V3 } from "./camera.ts";
import { covers, fillOut, pagesTouched, shadowRegion } from "../heightmap.ts";
import { BLOCK_FS, BLOCK_VS, GROUND_FS, GROUND_VS, INK_FS, PICK_FS, TUFT_FS, TUFT_VS } from "./shaders.ts";

/** A block of things that stand (v2/three/export.py write_pieces). */
/** Where a ground tile lies, by its name: a letter behind it is the mark of a world joined to the first (v2/three/join.py). */
export const tileAt = (name: string): [number, number] => name.split("_").map((v) => parseInt(v, 10)) as [number, number];
export interface BlockInfo { /** its vertices' folder, where they are not the world's own (extras.ts) */ v?: string; f: string; o: [number, number]; lo: V3; hi: V3; n: number; runs: [number, number][]; sheets: [number, number][]; t: number }
interface PlanInfo { tile_px: number; side_m: number; u0: number; levels: number; tiles: Record<string, Record<string, number>>; k_step: number }
export interface WorldInfo {
  scene: string; release: string; tones: number[][]; holes: { at: [number, number]; size: number[]; list: number[][] }; block_m: number; plan: PlanInfo; z: [number, number]; ink: number;
  height: { file: string; e0: number; n0: number; step: number; width: number; height: number; lo: number; hi: number; unit: number;
    /** a large area's: in pages of this many cells (height/), and the lowest and highest of each box of `box` cells */
    page?: number; box?: number; boxes?: [number, number]; /** those in a byte each (light_files.py reach) */ reach?: boolean };
  blocks: BlockInfo[]; trees: { summer: BlockInfo[]; bare: BlockInfo[] };
  /** of the trees in files of their own (light_files.py index): how many; `trees` has them once they are fetched */
  apart?: { summer?: number; bare?: number };
  /** the buildings of glass (glass.ts) */
  glass?: GlassRow[];
  /** where steep ground is walls of concrete (an airport): place and reach (extras) */
  concrete?: V3[];
  /** the extras' word on which part of a far block stands for which square */
  shares?: Record<string, [number, number][]>;
  joined?: { world: string; mark: string; buildings_from: number }[];
  /** The whole once more in few triangles, for a view under `scale` (v2/three/city.py). */
  far?: { scale: number; /** of the extras, those seen from afar too: they stand in for nothing */ more?: BlockInfo[]; blocks: BlockInfo[]; trees: { summer: BlockInfo[]; bare: BlockInfo[] } };
}
/** The heights in use: all of them, or the pages round the view (every stride-th cell of them). */
interface Terrain { key: string; e0: number; n0: number; step: number; w: number; h: number; z: THREE.DataTexture; slope: THREE.DataTexture; data: Float32Array; steep: Uint8Array }
export type WorldIndex = ReleaseIndex & { world: WorldInfo };
type CutBlocks = CutLandmark & { blocks: BlockInfo[] };

const TUFTS_ALL = 0.55;          // under this scale (screen px a map px) a share of the leaf tufts is drawn, each larger
const GRID = 64;                 // cells along a ground tile's mesh: half a metre at the finest zoom, as the terrain
const STEEP = 0.8, STEEP_BOX = 16;             // over this gradient a tile's mesh is finer (or a cliff has saw teeth); looked up by boxes of cells
/** A block's sheets, by size: a quarter of it, half, the whole; each from its scale on (screen px a map px). */
const SIZES = [{ name: "q", k: 0.25, from: 0 }, { name: "h", k: 0.5, from: 0.45 }, { name: "", k: 1, from: 1.1 }] as const;
/** Kept in all, MB, what is in view apart. One view of a large window fills some 600 of it: with room for no more than that, a place left for
 *  another was loaded again on coming back (the owner, 2 Jan 2027). So a computer keeps three or four; the rest is given back while the page is hidden. */
const MB_LEAST = small() ? { ground: 96, blocks: 192 } : { ground: 256, blocks: 512 }, MB = small() ? MB_LEAST : roomy() ? { ground: 960, blocks: 1280 } : { ground: 640, blocks: 768 };
const REST_MS = 120;             // the view has not changed for this long: what the pointer asks is read back
const STAND_IN = 3;
const ABOVE_M = 260, BELOW_M = 60;             // what the depths leave room for over and under the map (fireworks, a tunnel)

interface Tile { tex: Record<string, THREE.Texture>; ready: boolean; rank: number; used: number; /** the picture it was last in view in, 0: only fetched ahead */ seen: number; bytes: number }
interface Block { info: BlockInfo; group: THREE.Group; ready: boolean; mats: THREE.RawShaderMaterial[]; sheets: { t: (THREE.Texture | undefined)[]; asked: number }[]; want: number;
  /** which is fetched first (FAR_RANK and the like) */
  rank: number; used: number; seen: number; bytes: number }
/** What the last reading back saw: numbers and depths at half the frame's size, and the view they are of. */
interface Seen { id: Uint8Array; depth: Uint8Array; w: number; h: number; view: View; W: number; H: number; heading: number; tilt: number; range: [number, number] }

const FREE = ["const float S30 = 0.5;\nconst float C30 = 0.8660254037844386;", "uniform vec2 uTilt;\n#define S30 uTilt.x\n#define C30 uTilt.y"];
// a cast shadow is a place's, not the camera's: while the map turns, each place is looked up where it was in the frame before
const TURNED = [
  ["uniform float uTol; ", "uniform vec4 uPrevCam;        // the frame before: its heading's cos and sin, its tilt's sin and cos\nuniform vec2 uPrevRange;\nuniform float uTol; "],
  ["    if (q.x >= 0 && q.y >= 0 &&", `    float then = d01;
    if (uKeep == 3) {
      vec3 w = worldAt(gl_FragCoord.xy, d01);
      vec2 e = vec2(uPrevCam.x * w.x + uPrevCam.y * w.y, -uPrevCam.y * w.x + uPrevCam.x * w.y);
      float f = (e.y - e.x) * R2;
      vec2 m = vec2((e.x + e.y) * R2 - uFrame.x, uFrame.y - f * uPrevCam.z - w.z * uPrevCam.w) / uMpp;
      vec2 s = (m - uPrevView.xy) * uPrevView.z + uSize * 0.5;
      q = ivec2(floor(vec2(s.x, uSize.y - s.y)));
      then = ((f * uPrevCam.w - w.z * uPrevCam.z) * 100.0 - uPrevRange.x) / (uPrevRange.y - uPrevRange.x);
    }
    if (q.x >= 0 && q.y >= 0 &&`],
  ["wasD == d01 && all(lessThan(abs(was.gb - no), vec2(0.002))) : abs(wasD - d01) <= uTol;",
    "abs(wasD - d01) <= uTol && all(lessThan(abs(was.gb - no), vec2(0.006))) : abs(wasD - then) <= uTol && (uKeep == 2 || all(lessThan(abs(was.gb - no), vec2(0.1))));"],
  ["oDepth.r = wasD;", "if (uKeep != 3) oDepth.r = wasD;"],
];
if (!CAM_GLSL.includes(FREE[0])) throw new Error("the camera's GLSL has changed: three/world.ts FREE");

const ALL = [0xffffffff, 0xffffffff];
// what is fetched first: what stands in for the view, its ground, (0: the shadows, the names and the like,) its blocks from the middle of the
// screen outwards (0 to 10 more), among them what stands in for the land close by, their pictures in full; then what stands in for the
// land farther off, and the land round the view itself
const FAR_RANK = 40, GROUND_RANK = 20, NEAR_RANK = -15, CLOSE_RANK = -8, SHARP_LATER = 5, ROUND_RANK = -30, AHEAD_RANK = -50;
const FAR_AT_MOST = 0.3, NEAR_AREA = small() ? 20e6 : 50e6;       // map px of a view drawn of near blocks (some 500 of buildings, 900 MB in all)
const CLOSE = 2.2, FAR_AHEAD = small() ? 3 : 5;    // ... and what stands in, so many times
const UPLOAD_MS = 4, UPLOAD_STILL_MS = 25, UPLOAD_COVERED_MS = 60;      // for the GPU in a picture: while the map moves, at rest, and before the page is open
const BYTES_A_MS = 1.5e6;             // of a block's numbers, to the GPU
const AHEAD = 1.5;                    // once a view is there, what lies round it is fetched: a view this many times as wide
const TWIG_PX2 = 0.5;                // the least triangle of a leafless tree that is drawn (screen px squared)
/** How many of these, largest first, are over v. */
function largerThan(a: Float32Array, v: number): number { let lo = 0, hi = a.length; while (lo < hi) { const m = (lo + hi) >> 1; if (a[m] > v) lo = m + 1; else hi = m; } return lo; }
const WINDOWS_FROM = 0.05;            // the least scale at which the night's windows are drawn

export class WorldCompositor extends Compositor {
  three: THREE.WebGLRenderer;
  scene = new THREE.Scene();
  camera = new THREE.OrthographicCamera();
  world: WorldInfo;
  /** Drawn for these; every number that depends on them is asked of heading.ts. */
  private rt!: THREE.WebGLRenderTarget;
  private kept!: { fb: WebGLFramebuffer; albedo: WebGLTexture; normal: WebGLTexture; depth: WebGLTexture };
  private inkProg: Prog; private pickProg: Prog;
  private shared: Record<string, THREE.IUniform>;
  private terrain: Terrain | null = null;
  private reach: Uint16Array | null = null;           // the terrain's lowest and highest, box by box (paged heights only)
  private terrainFor = ""; private terrainBusy = false; private terrainAgain = 0;
  /** the marks of the worlds put side by side here, "" the first's (v2/three/join.py) */
  private get marks(): string[] { return this.marked ??= (this.world.joined ?? [{ mark: "" }]).map((j) => j.mark); }
  private marked?: string[];
  private heightPages = new Map<string, Uint8Array>();
  private grids: Map<number, THREE.BufferGeometry>;
  private planTiles = new Map<string, Tile>();
  private patches = new Map<string, { mesh: THREE.Mesh; lo: V3; hi: V3; mat: THREE.RawShaderMaterial; used: number }>();
  private blocks = new Map<string, Block>();
  private failed = new Map<string, number>();
  private shares: Record<string, [number, number][]> | null = null;      // which vertices of a far block stand for which square (city.py far_shares)
  private lacking = 0;
  private crops = new THREE.DataTexture(table(180), CROPS.length * PHASES, 3, THREE.RGBAFormat, THREE.FloatType); private cropDay = -1;      // the fields today
  private quadGeo: THREE.InstancedBufferGeometry;
  private version = 0;             // counts what has arrived: the map is drawn again then
  private drawn = "";
  private moved = 0;
  private pick: { fb: WebGLFramebuffer; tex: WebGLTexture[]; w: number; h: number; buf: WebGLBuffer } | null = null;
  private reading: { sync: WebGLSync; seen: Seen; key: string } | null = null;
  private seen: Seen | null = null;
  private seenFor = "";
  private tubes: { data: TunnelsData; heading: number; tilt: number } | null = null;
  private box: [V3, V3];
  onSeen: () => void = () => {};
  override stats = { tilesDrawn: 0, tilesMissing: 0, tunnelVehicles: 0, shadowKeep: 0, tilesMB: 0, uploadMax: 0 };
  worldStats = { triangles: 0, calls: 0, blocks: 0, groundMB: 0, blocksMB: 0, mapDraws: 0 };

  constructor(canvas: HTMLCanvasElement, idx: ReleaseIndex) {
    super(canvas, idx);
    this.world = (idx as WorldIndex).world;
    this.gl.getExtension("EXT_color_buffer_float");
    this.three = new THREE.WebGLRenderer({ canvas, context: this.gl });
    this.three.setClearColor(0x000000, 0);
    this.three.info.autoReset = false;
    this.three.sortObjects = false;
    this.three.debug.checkShaderErrors = !!new URLSearchParams(location.search).get("glsl");      // (asking stops the page until the driver has compiled)
    this.inkProg = this.make(FULL_VS, INK_FS);
    if (!small()) { this.softFocus = true; this.progFocus = this.make(FOCUS_VS, FOCUS_FS); }
    this.pickProg = this.make(FULL_VS, PICK_FS);
    this.camera.matrixAutoUpdate = false;
    this.scene.matrixWorldAutoUpdate = true;
    const pal = idx.palette, rgb = (g: string, n: string) => new THREE.Vector3(...pal[g][n].rgb.map((v) => v / 255) as V3);
    const tones = this.world.tones.map((c) => new THREE.Vector3(...c.map((v) => v / 255) as V3));
    const holes = this.world.holes.list, room = (n: number, k: number, f: (h: number[]) => number[]) => { const a = new Float32Array(n * k); a.set(holes.flatMap(f)); return a; };
    this.shared = { uHoles: { value: holes.length }, uHole: { value: room(32, 4, (h) => h.slice(0, 4)) }, uHoleZ: { value: room(32, 1, (h) => [h[4]]) },
      uHoleAt: { value: new THREE.Vector2(...this.world.holes.at) }, uHoleSize: { value: this.world.holes.size }, uOff: { value: 0 }, uOpen: { value: new THREE.Vector2(1, 1) }, uCrops: { value: this.crops }, uFwd: { value: new THREE.Vector3() }, uRight: { value: new THREE.Vector3() }, uUp: { value: new THREE.Vector3() },
      uPx: { value: 1 }, uWait: { value: ALL }, uGrow: { value: 1 }, uZPerM: { value: 1 }, uTones: { value: tones }, uPaper: { value: rgb("ink", "paper") }, uInk: { value: rgb("ink", "line_soft") }, uZ: { value: null }, uSlope: { value: null },
      uCells: { value: new THREE.Vector2(this.world.height.width, this.world.height.height) }, uCutN: { value: 0 }, uCutIdx: { value: new Float32Array(16).fill(-1) } };
    const G = glassTable(this.world.glass ?? [], idx.camera.origin_en), table = new THREE.DataTexture(G.data, GLASS_W, G.h, THREE.RGBAFormat, THREE.FloatType);
    table.needsUpdate = true;
    this.shared.uConcrete = { value: [0, 1, 2, 3].map((i) => new THREE.Vector3(...(this.world.concrete?.[i] ?? [0, 0, 0]))) };
    Object.assign(this.shared, { uGlass: { value: table }, uGlassAt: { value: new THREE.Vector2(...idx.camera.origin_en) } });
    this.grids = new Map([GRID, GRID * 2].map((n) => {
      const g = new THREE.BufferGeometry(), at: number[] = [], ix: number[] = [];
      for (let j = 0; j <= n; j++) for (let i = 0; i <= n; i++) at.push(i / n, j / n);
      for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) { const a = j * (n + 1) + i; ix.push(a, a + 1, a + n + 2, a, a + n + 2, a + n + 1); }
      g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(at), 2));
      g.setIndex(ix);
      g.boundingSphere = new THREE.Sphere();              // (what is in view is told here: three.js's own is never asked for)
      return [n, g];
    }));
    this.quadGeo = new THREE.InstancedBufferGeometry();
    this.quadGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array([-1, -1, 1, -1, 1, 1, -1, 1]), 2));
    this.quadGeo.setIndex([0, 1, 2, 0, 2, 3]);
    const o = idx.camera.origin_en, P = idx.polygon_en, W = this.world;
    const e = P.map((p) => p[0] - o[0]), n = P.map((p) => p[1] - o[1]);
    this.box = [[Math.min(...e) - 60, Math.min(...n) - 60, W.z[0] - BELOW_M], [Math.max(...e) + 60, Math.max(...n) + 60, W.z[1] + ABOVE_M]];
    this.aim(idx.camera.heading ?? 0, getTilt());
    this.hand();
    this.ahead = false;
    void this.loadTerrain();
    if (this.world.far) fetchJSON<Record<string, [number, number][]>>("far_shares.json", FAR_RANK + 20).then((s) => {
      this.shares = { ...s, ...(this.world.shares ?? {}) };
      for (const b of this.blocks.values()) {               // (those that were quicker)
        const c = b.ready && this.cells(b.info), g = (b.group.children[0] as THREE.Mesh | undefined)?.geometry;
        if (c && g) g.setAttribute("aCell", new THREE.BufferAttribute(c, 1));
      }
      this.version++; this.onTile();
    }, () => { /* a world without: nothing stands in */ });
  }

  /** three.js's own idea of the context's state is forgotten, and what the raw passes count on is put back. */
  private hand() {
    const gl = this.gl;
    this.three.resetState();
    gl.bindVertexArray(null);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.disable(gl.CULL_FACE); gl.disable(gl.BLEND); gl.disable(gl.SCISSOR_TEST); gl.colorMask(true, true, true, true);
  }
  private raw(t: THREE.Texture): WebGLTexture { return (this.three.properties.get(t) as { __webglTexture: WebGLTexture }).__webglTexture; }

  // -------------------------------------------------------------------------------------------- the camera
  /** Turn (quarter turns, any number) and tilt (degrees above the horizon) the camera. */
  aim(heading: number, tilt: number) {
    setTilt(clampTilt(tilt));
    this.idx.camera.heading = heading;
    const [a, b] = depthRange(this.box[0], this.box[1], heading);
    this.idx.depth_cm = [a * 100, b * 100];
    if (this.tun) this.tun.range = this.idx.depth_cm;
  }
  /** The area on the map now (idx.extent_px is the first camera's). */
  extent(): [number, number, number, number] {
    const [lo, hi] = this.box, c = this.idx.camera, z: [number, number] = [this.world.z[0], this.world.z[1]];
    return boxOnMap([lo[0] + 60, lo[1] + 60, z[0]], [hi[0] - 60, hi[1] - 60, z[1]], this.heading, c.frame, c.mpp);
  }

  protected override source(text: string): string {
    let t = text.replace(FREE[0], FREE[1]);
    if (text === SHADOW_FS) for (const [was, is] of TURNED) {
      if (!t.includes(was)) throw new Error("the shadows' GLSL has changed: three/world.ts TURNED");
      t = t.replace(was, is);
    }
    return t;
  }
  private kept4 = { head: [1, 0] as [number, number], tilt: [0.5, 1] as [number, number], range: [0, 1] as [number, number], of: "" };
  private camKey() { return `${this.heading}|${getTilt()}`; }
  protected override turned(): boolean { return this.kept4.of !== this.camKey(); }
  protected override setTurned(p: Prog) {
    const k = this.kept4;
    p.f("uPrevCam", ...k.head, ...k.tilt); p.f("uPrevRange", ...k.range);
    Object.assign(k, { head: headingCS(this.heading), tilt: tiltSC(), range: [...this.idx.depth_cm], of: this.camKey() });
  }
  protected override sameDepth(): number { return 2 / (this.idx.depth_cm[1] - this.idx.depth_cm[0]); }      // 2 cm: the same place rasterised again
  protected override setCam(p: Prog) { super.setCam(p); p.f("uTilt", ...tiltSC()); }
  protected override hasBare(): boolean { return this.world.trees.bare.length > 0 || !!this.world.apart?.bare; }
  private seasonKnown = false;                         // (from the first picture on)
  private treesAsked = new Set<string>();
  /** The season's trees of the near view, fetched when they are first wanted; until they are here the other season's, if those are. */
  private nearTrees(): BlockInfo[] {
    const T = this.world.trees, k = this.bare ? "bare" : "summer";
    if (this.seasonKnown && !this.treesHere() && !this.treesAsked.has(k)) {
      this.treesAsked.add(k); this.pending++;
      fetchDeflated<Columns>(`trees_${k}.json`).then((q) => { T[k] = rows(q); this.version++; },
        (e) => { console.warn("Trees' list failed", e); setTimeout(() => { this.treesAsked.delete(k); this.onTile(); }, 5000); })
        .finally(() => { this.pending--; this.onTile(); });
    }
    return T[k].length ? T[k] : T[this.bare ? "summer" : "bare"];
  }
  private treesHere(): boolean { const k = this.bare ? "bare" : "summer"; return this.seasonKnown && (!this.world.apart?.[k] || this.world.trees[k].length > 0); }
  private treesLack(view: View, off: Set<string>): number { return off.has("trees") || this.treesHere() || this.afar(view) ? 0 : 1; }
  /** On ground seen flat, or a wall seen from above, a pixel holds more depth than at 30 degrees. */
  protected override pixelStep(view: View): number {
    const [S, C] = tiltSC();
    return super.pixelStep(view) * Math.max(1, C / S / Math.sqrt(3));
  }

  private setCamera(view: View) {
    const c = this.idx.camera, h = this.heading, [d0, d1] = this.idx.depth_cm.map((v) => v / 100);
    const { right, up, fwd } = axes(h), mid = (d0 + d1) / 2;
    const T = unproject(view.cx, view.cy, mid, h, c.frame, c.mpp), k = c.mpp / view.scale / 2, cam = this.camera;
    cam.matrixWorld.set(right[0], up[0], -fwd[0], T[0], right[1], up[1], -fwd[1], T[1], right[2], up[2], -fwd[2], T[2], 0, 0, 0, 1);
    cam.matrix.copy(cam.matrixWorld);
    cam.matrixWorldInverse.copy(cam.matrixWorld).invert();
    cam.matrixWorldAutoUpdate = false;
    cam.left = -this.W * k; cam.right = this.W * k; cam.top = this.H * k; cam.bottom = -this.H * k;
    cam.near = d0 - mid; cam.far = d1 - mid;
    cam.updateProjectionMatrix();
    const U = this.shared;
    (U.uFwd.value as THREE.Vector3).set(...fwd); (U.uRight.value as THREE.Vector3).set(...right); (U.uUp.value as THREE.Vector3).set(...up);
    U.uPx.value = c.mpp / view.scale; U.uZPerM.value = 1 / (d1 - d0);
  }

  private inView(view: View, lo: ArrayLike<number>, hi: ArrayLike<number>): boolean {
    const c = this.idx.camera, b = boxOnMap(lo, hi, this.heading, c.frame, c.mpp), w = this.W / 2 / view.scale, h = this.H / 2 / view.scale;
    return b[0] < view.cx + w && b[2] > view.cx - w && b[1] < view.cy + h && b[3] > view.cy - h;
  }

  // -------------------------------------------------------------------------------------------- the ground
  private async loadTerrain() {
    const H = this.world.height;
    this.pending++;
    try {
      if (H.page) {                                    // (the pages come with the first view: needTerrain)
        const b = await fetchBin(H.reach ? "height_reach.bin" : "height_boxes.bin", H.boxes![1], H.reach ? 2 : 4, undefined, FAR_RANK + 20);
        if (!b) throw new Error("no terrain");
        this.reach = H.reach ? Uint16Array.from(b, (v, i) => v * 256 + (i & 1) * 255) : new Uint16Array(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength));
        this.patches.clear();
      } else {
        const b = await fetchBin(H.file, H.height, 2);
        if (!b) throw new Error("no terrain");
        await this.setTerrain("whole", b, H.e0, H.n0, H.step, H.width, H.height, () => true);
      }
    } catch (e) { console.warn("Terrain load failed", e); this.terrainAgain = performance.now() + 5000; setTimeout(() => void this.loadTerrain(), 5000); }
    finally { this.pending--; this.onTile(); }
  }

  /** A large area's heights round the view, page by page; what is there stays until they are. Whether they are. */
  private needTerrain(view: View): boolean {
    const H = this.world.height;
    if (!H.page) return !!this.terrain;
    if (!this.reach) return false;
    const mid = this.midHeight(view), b = this.box2(view, mid - 60, mid + 60), o = this.idx.camera.origin_en;
    const span = Math.max(b[2] - b[0], b[3] - b[1]) / H.step + H.page;
    const r = shadowRegion(H.width, H.height, H.page, ((b[0] + b[2]) / 2 + o[0] - H.e0) / H.step, ((b[1] + b[3]) / 2 + o[1] - H.n0) / H.step, span);
    const all = [r.stride, r.x, r.y].join("/");
    if (this.terrain?.key === all) { this.terrainFor = all; return true; }
    // (before the page opens, only the pages under the view: of the sixteen, four to nine)
    const seen = this.box2(view).map((v, i) => (v + o[i % 2] - (i % 2 ? H.n0 : H.e0)) / H.step), need = pagesTouched(r, seen), part = this.ahead ? null : need;
    const key = part ? `${all} ${part.join()}` : all, rank = this.terrain?.key.startsWith(all + " ") ? 0 : FAR_RANK + 10;
    this.terrainFor = key;
    if (this.terrain?.key === key) return true;
    const enough = covers(this.terrain?.key, all, need);           // (the view has its own; what comes now lies round it)
    const before = this.terrains.get(key);
    if (before) { this.standOn(before); return true; }
    if (this.terrainBusy || performance.now() < this.terrainAgain) return enough;
    this.terrainBusy = true; this.pending++;
    void (async () => {
      const all_ = new Uint8Array(r.w * r.h * 2), side = r.side, jobs: Promise<void>[] = [], kept = new Map<string, Uint8Array>();
      for (let j = 0; j < r.h; j += side) for (let i = 0; i < r.w; i += side) {
        if (part && (i < part[0] || j < part[1] || i >= part[2] || j >= part[3])) continue;
        const f = `height/${r.stride}_${r.x + i}_${r.y + j}.bin`, rows = Math.min(side, r.h - j), n = Math.min(side, r.w - i) * 2;
        jobs.push((async () => {
          const page = this.heightPages.get(f) ?? await fetchBin(f, rows, 2, undefined, rank);
          if (page?.length !== rows * n) throw new Error(`Incomplete terrain page ${f}`);
          kept.set(f, page);
          for (let k = 0; k < rows; k++) all_.set(page.subarray(k * n, (k + 1) * n), ((j + k) * r.w + i) * 2);
        })());
      }
      await Promise.all(jobs);
      if (part) fillOut(all_, r.w, r.h, 2, part);
      this.heightPages = kept;
      const shift = (1 - r.stride) / 2;
      await this.setTerrain(key, all_, H.e0 + (r.x * r.stride + shift) * H.step, H.n0 + (r.y * r.stride + shift) * H.step, H.step * r.stride, r.w, r.h, () => this.terrainFor === key);
    })().catch((e) => { console.warn("Terrain load failed", e); this.terrainAgain = performance.now() + 5000; })
      .finally(() => { this.terrainBusy = false; this.pending--; this.onTile(); });
    return enough;
  }

  /** Heights (two bytes each) as the textures the ground is drawn from, made a few milliseconds at a time. */
  private async setTerrain(key: string, b: Uint8Array, e0: number, n0: number, step: number, w: number, h: number, wanted: () => boolean) {
    const H = this.world.height, n = w * h, z = new Float32Array(n), s = new Uint16Array(n * 2), half = THREE.DataUtils.toHalfFloat;
    const bw = Math.ceil(w / STEEP_BOX), steep = new Uint8Array(bw * Math.ceil(h / STEEP_BOX));
    let t = performance.now();
    const breathe = async () => { if (performance.now() - t > (this.ahead ? 5 : 40)) { await new Promise((ok) => setTimeout(ok)); t = performance.now(); } return wanted(); };
    for (let j = 0, i = 0; j < h; j++) {
      for (let k = 0; k < w; k++, i++) z[i] = H.lo + (b[2 * i] + 256 * b[2 * i + 1]) * H.unit;
      if ((j & 15) === 15 && !await breathe()) return;
    }
    for (let j = 0, i = 0; j < h; j++) {
      const d = Math.max(j - 1, 0), u = Math.min(j + 1, h - 1);
      for (let k = 0; k < w; k++, i++) {
        const l = Math.max(k - 1, 0), r = Math.min(k + 1, w - 1), v = z[i];
        s[2 * i] = half((z[j * w + r] - z[j * w + l]) / ((r - l) * step));
        s[2 * i + 1] = half((z[u * w + k] - z[d * w + k]) / ((u - d) * step));
        if (j < h - 1 && k < w - 1) {
          const dx = z[i + 1] - v, dy = z[i + w] - v;
          if (dx * dx + dy * dy > (STEEP * step) ** 2) steep[Math.floor(j / STEEP_BOX) * bw + Math.floor(k / STEEP_BOX)] = 1;
        }
      }
      if ((j & 15) === 15 && !await breathe()) return;
    }
    const tz = new THREE.DataTexture(z, w, h, THREE.RedFormat, THREE.FloatType);
    const ts = new THREE.DataTexture(s, w, h, THREE.RGFormat, THREE.HalfFloatType);
    ts.minFilter = ts.magFilter = THREE.LinearFilter;
    tz.needsUpdate = ts.needsUpdate = true;
    this.standOn({ key, e0, n0, step, w, h, z: tz, slope: ts, data: z, steep });
  }
  /** The last few areas' heights, ready to be drawn from: on coming back to one it is there at once. The GPU holds the one in use only. */
  private terrains = new Map<string, NonNullable<WorldCompositor["terrain"]>>();
  private standOn(T: NonNullable<WorldCompositor["terrain"]>) {
    const was = this.terrain;
    this.terrain = T;
    this.terrains.delete(T.key); if (!T.key.includes(" ")) this.terrains.set(T.key, T);
    if (this.terrains.size > KEPT_AREAS) this.terrains.delete(this.terrains.keys().next().value!);
    this.shared.uZ.value = T.z; this.shared.uSlope.value = T.slope;
    (this.shared.uCells.value as THREE.Vector2).set(T.w, T.h);
    was?.z.dispose(); was?.slope.dispose();
    for (const p of this.patches.values()) p.mat.dispose();
    this.patches.clear();                              // (each knows its place on the grid there was)
    this.version++;
  }

  /** The box on the ground of what the view can show between two heights (all there are, if none are given). */
  private box2(view: View, z0 = this.world.z[0], z1 = this.world.z[1]) {
    const c = this.idx.camera;
    return groundBox(view.cx, view.cy, this.W / view.scale, this.H / view.scale, z0, z1, this.heading, c.frame, c.mpp);
  }

  /** The box on the ground [e0, n0, e1, n1] of all the view can show, whatever its height. */
  groundIn(view: View) { return this.box2(view); }

  /** The pages of night windows the view shows (v2/three/city.py window_pages). They light the far view's plain fronts
   *  too; none from so far off that a house is a few pixels, where the street lamps make the night. */
  windowPages(view: View, grid: { m: number; pages: string[] }): string[] {
    return this.finely(view) < WINDOWS_FROM ? [] : squaresIn(this.box2(view), grid.m, grid.pages);
  }

  /** The far view's fronts have no openings, and their windows, set back in the wall, still show. */
  protected override plainFronts(view: View): boolean { return this.afar(view); }
  protected override windowEps(view: View): number { return Math.max(this.plainFronts(view) ? 1.5 : 0, super.windowEps(view)); }

  /** The terrain's lowest and highest over a square of the plan (its own box, for what is in view). */
  private heights(x: number, y: number, side: number): [number, number] {
    const H = this.world.height, T = this.terrain, o = this.idx.camera.origin_en, r = side * Math.SQRT1_2;
    const u = this.world.plan.u0 + (x + 0.5) * side, f = (y + 0.5) * side;
    const e = (u - f) * Math.SQRT1_2 + o[0], n = (u + f) * Math.SQRT1_2 + o[1];
    const c = (v: number, m: number) => Math.max(0, Math.min(m - 1, Math.floor(v)));
    let lo = Infinity, hi = -Infinity;
    if (H.page) {
      const q = this.reach, [w, h] = H.boxes!, B = H.box! * H.step;
      if (!q) return this.world.z;
      const j1 = c((e + r - H.e0) / B, w), i1 = c((n + r - H.n0) / B, h);
      for (let i = c((n - r - H.n0) / B, h); i <= i1; i++) for (let j = c((e - r - H.e0) / B, w); j <= j1; j++) {
        lo = Math.min(lo, q[(i * w + j) * 2]); hi = Math.max(hi, q[(i * w + j) * 2 + 1]);
      }
      return [H.lo + lo * H.unit, H.lo + hi * H.unit];
    }
    if (!T) return this.world.z;
    const j0 = c((e - r - T.e0) / T.step, T.w), j1 = c((e + r - T.e0) / T.step + 1, T.w);
    const i0 = c((n - r - T.n0) / T.step, T.h), i1 = c((n + r - T.n0) / T.step + 1, T.h), s = Math.max(1, Math.floor((j1 - j0) / 64));
    for (let i = i0; i <= i1; i += s) for (let j = j0; j <= j1; j += s) { const v = T.data[i * T.w + j]; if (v < lo) lo = v; if (v > hi) hi = v; }
    return [lo - (s > 1 ? 4 : 0), hi + (s > 1 ? 4 : 0)];
  }

  /** The ground's height at a place (m from the origin), as finely as it is known now; null outside the area. */
  private zAt(e: number, n: number): number | null {
    const H = this.world.height, T = this.terrain, o = this.idx.camera.origin_en;
    if (T) {
      const j = Math.floor((e + o[0] - T.e0) / T.step), i = Math.floor((n + o[1] - T.n0) / T.step);
      if (i >= 0 && j >= 0 && i < T.h && j < T.w) return T.data[i * T.w + j];
    }
    if (!H.page || !this.reach) return null;
    const [w, h] = H.boxes!, B = H.box! * H.step, j = Math.floor((e + o[0] - H.e0) / B), i = Math.floor((n + o[1] - H.n0) / B);
    return i < 0 || j < 0 || i >= h || j >= w ? null : H.lo + (this.reach[(i * w + j) * 2] + this.reach[(i * w + j) * 2 + 1]) / 2 * H.unit;
  }

  /** The mesh of a tile around e, n (m from the origin): finer where there is steep ground. */
  private meshFor(e: number, n: number, side: number): THREE.BufferGeometry {
    const H = this.terrain, st = H?.steep, o = this.idx.camera.origin_en;
    if (!H) return this.grids.get(GRID)!;
    const bw = Math.ceil(H.w / STEEP_BOX), bh = Math.ceil(H.h / STEEP_BOX), r = side / 2, B = STEEP_BOX * H.step, i0 = Math.floor((n + o[1] - H.n0) / B), j0 = Math.floor((e + o[0] - H.e0) / B), m = Math.ceil(side * Math.SQRT1_2 / B) + 1;
    if (st) for (let i = Math.max(0, i0 - m); i <= Math.min(bh - 1, i0 + m); i++) for (let j = Math.max(0, j0 - m); j <= Math.min(bw - 1, j0 + m); j++) {
      if (!st[i * bw + j]) continue;
      const de = (j + 0.5) * B + H.e0 - o[0] - e, dn = (i + 0.5) * B + H.n0 - o[1] - n;       // (the tile lies aslant on the terrain's cells)
      if (Math.max(Math.abs(de + dn), Math.abs(dn - de)) * Math.SQRT1_2 < r + B * Math.SQRT1_2) return this.grids.get(GRID * 2)!;
    }
    return this.grids.get(GRID)!;
  }

  /** The ground's height at the middle of the view (m): what is there, where no reading back says it. */
  midHeight(view: View): number {
    const H = this.world.height, c = this.idx.camera, [S, C] = tiltSC();
    let at = (H.lo + H.hi) / 2;
    for (let k = 0; k < 6; k++) {
      const P = unproject(view.cx, view.cy, ((c.frame.sy1 - view.cy * c.mpp) * C - at) / S, this.heading, c.frame, c.mpp);
      const z = this.zAt(P[0], P[1]);
      if (z === null) break;
      at = z;
    }
    return at;
  }

  override level(view: View): number {
    const z = Math.floor(Math.log2((this.idx.detail ?? 1) / Math.max(this.finely(view), 1e-6)) + 0.25);
    return Math.max(0, Math.min((this.idx as WorldIndex).world.plan.levels, z));
  }

  private patch(z: number, name: string) {
    const key = `${z}/${name}`;
    let p = this.patches.get(key);
    if (!p) {
      const [x, y] = tileAt(name), P = this.world.plan, H = this.terrain ?? this.world.height, side = P.side_m * 2 ** z, o = this.idx.camera.origin_en;
      const u = P.u0 + (x + 0.5) * side, f = (y + 0.5) * side, e = (u - f) * Math.SQRT1_2, n = (u + f) * Math.SQRT1_2, r = side * Math.SQRT1_2;
      const mat = new THREE.RawShaderMaterial({ glslVersion: THREE.GLSL3, vertexShader: GROUND_VS, fragmentShader: GROUND_FS, side: THREE.DoubleSide,
        uniforms: { ...this.shared, uGrid: { value: new THREE.Vector3((e + o[0] - H.e0) / H.step, (n + o[1] - H.n0) / H.step, 1 / H.step) }, uSide: { value: side },
          uAbs: { value: new THREE.Vector2(e + o[0], n + o[1]) }, uSub: { value: new THREE.Vector4(0, 0, 1, 1) }, uSplit: { value: 0 },
          uC: { value: null }, uD: { value: null }, uR: { value: null }, uW: { value: null }, uG: { value: null }, uK: { value: null } } });
      const mesh = new THREE.Mesh(this.meshFor(e, n, side), mat);
      mesh.position.set(e, n, 0);
      mesh.frustumCulled = false;
      const [lo, hi] = this.heights(x, y, side);
      p = { mesh, lo: [e - r, n - r, lo], hi: [e + r, n + r, hi], mat, used: 0 };
      // (before the terrain is there its box is the whole map's: made again once it is)
      if (this.terrain) this.patches.set(key, p);
    }
    p.used = this.frameNo;
    return p;
  }

  private texture(img: ImageBitmap | Uint8Array, w: number, h: number, smooth: boolean, channels = 4): THREE.Texture {
    const t = img instanceof Uint8Array ? new THREE.DataTexture(img, w, h, channels === 1 ? THREE.RedFormat : THREE.RGBAFormat) : new THREE.Texture(img);
    t.flipY = false; t.premultiplyAlpha = false; t.unpackAlignment = 1; t.colorSpace = THREE.NoColorSpace;
    t.generateMipmaps = smooth;
    t.magFilter = smooth ? THREE.LinearFilter : THREE.NearestFilter;
    t.minFilter = smooth ? THREE.LinearMipmapLinearFilter : THREE.NearestFilter;
    t.anisotropy = smooth ? 4 : 1;
    t.needsUpdate = true;
    return t;
  }
  /** To the GPU in a frame's own time (Compositor.upload), then `done`. */
  private queue(rank: Rank, texs: THREE.Texture[], done: () => void) {
    this.uploads.push({ rank, run: () => {
      this.three.resetState();
      for (const t of texs) { this.three.initTexture(t); const i = t.image as unknown; if (typeof ImageBitmap !== "undefined" && i instanceof ImageBitmap) i.close(); }
      this.hand();
      done();
      this.version++;
    } });
    this.onTile();
  }
  private again(key: string, forget: () => void) {
    const n = (this.failed.get(key) ?? 0) + 1;
    this.failed.set(key, n);
    setTimeout(() => { forget(); this.onTile(); }, retryWaitMs(n));
  }

  /** A square of the plan: its one picture, or its layers' own when one of them is off. */
  private planTile(z: number, name: string, split: boolean, load = true, rank = GROUND_RANK + z): Tile | null | undefined {
    const has = this.world.plan.tiles[String(z)]?.[name];
    if (has === undefined) return null;
    const key = `${z}/${name}${split ? "/s" : ""}`;
    let t = this.planTiles.get(key);
    if (!t) {
      if (!load) return undefined;
      const tt: Tile = t = { tex: {}, ready: false, rank, used: this.frameNo, seen: 0, bytes: 512 * 512 * (split ? 2 * 5.34 + 5 + ((has & 1 ? 1 : 0) + (has & 2 ? 1 : 0)) * 5.34 : 9.4) };      // (as the parts below)
      this.planTiles.set(key, tt);
      this.pending++;
      const at = `plan/${z}/${name}.`, wanted = () => this.frameNo - tt.used <= 8, first = () => tt.rank;
      const parts: [string, Promise<ImageBitmap | Uint8Array | null>][] = [["uD", fetchBin(`${at}d.bin`, 512, 4, wanted, first)]];
      parts.push(["uC", fetchImage(`${at}c.avif`, wanted, first)]);
      if (split) {                                             // and what the picture hides (v2/three/plan.py lean)
        parts.push(["uR", fetchImage(`${at}r.avif`, wanted, first)], ["uK", fetchBin(`${at}k.bin`, 512, 1, wanted, first)]);
        if (has & 1) parts.push(["uW", fetchImage(`${at}w.avif`, wanted, first)]);
        if (has & 2) parts.push(["uG", fetchImage(`${at}g.avif`, wanted, first)]);
      }
      Promise.all(parts.map((p) => p[1])).then((got) => {
        got.forEach((g, i) => { if (g) tt.tex[parts[i][0]] = this.texture(g, 512, 512, !(g instanceof Uint8Array), parts[i][0] === "uK" ? 1 : 4); });
        if (!tt.tex.uC || !tt.tex.uD) throw new Error(`no ground ${key}`);
        this.queue(first, Object.values(tt.tex), () => { tt.ready = true; });
        this.failed.delete(key);
      }).catch((e) => {
        const forget = () => { if (this.planTiles.get(key) === tt) this.planTiles.delete(key); };
        if (e instanceof Stale) forget(); else this.again(key, forget);
      })
        .finally(() => { this.pending--; this.onTile(); });
    }
    t.rank = t.used === this.frameNo ? Math.max(t.rank, rank) : rank; t.used = this.frameNo;
    if (rank > CLOSE_RANK) t.seen = this.frameNo;
    return t.ready ? t : undefined;
  }

  private tiled = new Map<number, Map<number, string[]>>();
  /** The names of a level's tiles by their place, those of the worlds side by side in the order of these. */
  private tilesAt(z: number, has: Record<string, unknown>): Map<number, string[]> {
    let T = this.tiled.get(z);
    if (!T) {
      this.tiled.set(z, T = new Map());
      const rank = new Map(this.marks.map((m, i) => [m, i]));
      const of = (name: string) => rank.get(name.replace(/^-?\d+_-?\d+/, "")) ?? -1;
      for (const name of Object.keys(has)) {
        if (of(name) < 0) continue;
        const [x, y] = tileAt(name), k = x * 65536 + y, at = T.get(k);
        if (at) at.push(name); else T.set(k, [name]);
      }
      for (const at of T.values()) if (at.length > 1) at.sort((a, b) => of(a) - of(b));
    }
    return T;
  }

  private wantedGround(view: View, z = this.level(view)): [number, string, ReturnType<WorldCompositor["patch"]>][] {
    const out: [number, string, ReturnType<WorldCompositor["patch"]>][] = [];
    const P = this.world.plan, side = P.side_m * 2 ** z, has = P.tiles[String(z)], [e0, n0, e1, n1] = this.box2(view), R = Math.SQRT1_2;
    // the plan's squares that the ground in view can lie in (u across the first camera's picture, f away from it)
    const u = [(e0 + n0) * R, (e1 + n1) * R], f = [(n0 - e1) * R, (n1 - e0) * R];
    for (let y = Math.floor(f[0] / side); y <= f[1] / side; y++) for (let x = Math.floor((u[0] - P.u0) / side); x <= (u[1] - P.u0) / side; x++) {
      for (const name of this.tilesAt(z, has).get(x * 65536 + y) ?? []) {      // (worlds side by side: along a border each has its part of a tile)
        const p = this.patch(z, name);
        if (this.inView(view, p.lo, p.hi)) out.push([z, name, p]);
      }
    }
    return out;
  }

  // -------------------------------------------------------------------------------------------- what stands
  private blockMat(o: [number, number], size: [number, number] | null) {
    const a = this.idx.camera.origin_en;
    void a;
    return new THREE.RawShaderMaterial({ glslVersion: THREE.GLSL3, vertexShader: BLOCK_VS, fragmentShader: BLOCK_FS, side: THREE.DoubleSide,
      uniforms: { ...this.shared, uAbs: { value: new THREE.Vector2(...o) }, uSheet: { value: null }, uSheetSize: { value: new THREE.Vector3(...(size ?? [1, 1]), 0) } } });
  }

  private block(info: BlockInfo, rank = 0): Block {
    let b = this.blocks.get(info.f);
    if (!b) {
      const O = this.idx.camera.origin_en;
      const bb: Block = b = { info, group: new THREE.Group(), ready: false, mats: [], sheets: info.sheets.map(() => ({ t: [], asked: 0 })), want: 0, rank, used: this.frameNo, seen: 0,
        bytes: info.n * VERTEX_BYTES + info.t * TUFT_BYTES };
      bb.group.position.set(info.o[0] - O[0], info.o[1] - O[1], 0);
      this.blocks.set(info.f, bb);
      this.pending++;
      const at = `${info.v ?? ""}blocks/${info.f}`, wanted = () => this.frameNo - bb.used <= 8, first = () => bb.rank;
      Promise.all([info.n || !info.t ? fetchBlock<Tris>(at + ".v", info.f.startsWith("bare") ? "twigs" : "tris", info.n, VERTEX_BYTES, wanted, first) : null,
        info.t ? fetchBlock<Tufts>(at + ".t", "tufts", info.t, TUFT_BYTES, wanted, first) : null]).then(([v, t]) => {
        this.failed.delete(info.f);
        // (three.js sends its numbers to the GPU when it is first drawn)
        this.uploads.push({ rank: first, later: bb.bytes / BYTES_A_MS, run: () => {
          if (this.blocks.get(info.f) !== bb) return;
          if (info.n) bb.group.add(this.triangles(bb, v!));
          if (t) bb.group.add(this.tufts(t, info));
          bb.ready = true; this.version++;
        } });
      }).catch((e) => {
        const forget = () => { if (this.blocks.get(info.f) === bb) this.blocks.delete(info.f); };
        if (e instanceof Stale) return forget();                  // (the reader has moved on: asked anew if they come back)
        console.warn("Block load failed", info.f, e); this.again(info.f, forget);
      })
        .finally(() => { this.pending--; this.onTile(); });
    }
    // (asked for twice in a picture, as in view and as round it: the higher)
    b.rank = b.used === this.frameNo ? Math.max(b.rank, rank) : rank; b.used = this.frameNo;
    if (rank > AHEAD_RANK) b.seen = this.frameNo;
    return b;
  }

  /** Once the GPU has a block's numbers the page keeps no copy (a view of the city held some 200 MB of them). */
  private handOver(g: THREE.BufferGeometry, but = "") {
    for (const [name, a] of Object.entries(g.attributes)) if (name !== but) (a as THREE.BufferAttribute).onUpload(function (this: THREE.BufferAttribute) { (this as { array: unknown }).array = null; });
  }

  /** VERTEX rows apart, as three.js wants its attributes. */
  private triangles(b: Block, { pos, nrm, col, uv, meta, ext, areas }: Tris): THREE.Mesh {
    const g = new THREE.BufferGeometry();
    if (areas) g.userData.areas = areas;
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    g.setAttribute("aNrm", new THREE.BufferAttribute(nrm, 4, true));
    g.setAttribute("aCol", new THREE.BufferAttribute(col, 4, true));
    g.setAttribute("aUV", new THREE.BufferAttribute(uv, 2));
    g.setAttribute("aMeta", new THREE.BufferAttribute(meta, 4));
    g.setAttribute("aExt", new THREE.BufferAttribute(ext, 2));
    const cells = this.cells(b.info);
    if (cells) g.setAttribute("aCell", new THREE.BufferAttribute(cells, 1));
    b.info.runs.forEach(([first, count], i) => {
      b.mats.push(this.blockMat(b.info.o, b.info.sheets[i] ?? null));
      if (count) g.addGroup(first, count, i);
    });
    this.handOver(g);
    g.boundingSphere = new THREE.Sphere();
    const m = new THREE.Mesh(g, b.mats);
    m.frustumCulled = false;                       // (what is in view is told by the block's own box)
    return m;
  }

  /** A far block's squares, to each vertex. */
  private cells(info: BlockInfo): Float32Array | null {
    const s = this.shares?.[info.f];
    if (!s) return null;
    const c = new Float32Array(info.n);
    let at = 0;
    for (const [cell, n] of s) c.fill(cell, at, at += n);
    return at === info.n ? c : null;
  }
  private tuftMat: THREE.RawShaderMaterial | null = null;
  private tufts({ c, rb, light, dark, id, first }: Tufts, info: BlockInfo): THREE.Mesh {
    const n = info.t, g = new THREE.InstancedBufferGeometry();
    g.index = this.quadGeo.index; g.setAttribute("position", this.quadGeo.getAttribute("position"));
    g.userData.first = first;
    g.setAttribute("iC", new THREE.InstancedBufferAttribute(c, 3));
    g.setAttribute("iRB", new THREE.InstancedBufferAttribute(rb, 2));
    g.setAttribute("iLight", new THREE.InstancedBufferAttribute(light, 4, true));
    g.setAttribute("iDark", new THREE.InstancedBufferAttribute(dark, 4, true));
    g.setAttribute("iId", new THREE.InstancedBufferAttribute(id, 2));
    g.instanceCount = n;
    this.handOver(g, "position");
    g.boundingSphere = new THREE.Sphere();
    this.tuftMat ??= new THREE.RawShaderMaterial({ glslVersion: THREE.GLSL3, vertexShader: TUFT_VS, fragmentShader: TUFT_FS, side: THREE.DoubleSide, uniforms: { ...this.shared } });
    let mat = this.tuftMat;
    if (info.f.startsWith("far-")) {
      const cell = new Float32Array(n), at = (v: number) => Math.max(0, Math.min(SIDE - 1, Math.floor(v / NEAR_M)));
      for (let k = 0; k < n; k++) cell[k] = at(c[3 * k + 1]) * SIDE + at(c[3 * k]);
      g.setAttribute("iCell", new THREE.InstancedBufferAttribute(cell, 1));
      mat = new THREE.RawShaderMaterial({ glslVersion: THREE.GLSL3, vertexShader: TUFT_VS, fragmentShader: TUFT_FS, side: THREE.DoubleSide, uniforms: { ...this.shared } });
    }
    const m = new THREE.Mesh(g, mat);
    m.frustumCulled = false;
    return m;
  }

  /** The block's sheets at the size the view asks for (a quarter of it first); whether they are there. */
  private sheetsOf(b: Block, view: View): boolean {
    let want = 0, ok = true;
    SIZES.forEach((s, i) => { if (this.finely(view) >= s.from) want = i; });
    b.want = want;
    b.sheets.forEach((s, i) => {
      if (!s.t[want]) {
        ok = false;
        for (const n of want ? [0, want] : [0]) {
          if (s.asked & (1 << n) || (n < want && s.t.some(Boolean))) continue;
          s.asked |= 1 << n;
          this.pending++;
          const [w, h] = b.info.sheets[i], { name, k } = SIZES[n], sharp = n ? SHARP_LATER : 0, rank = () => b.rank - sharp;
          fetchImage(`blocks/${b.info.f}_${i}${name}.webp`, () => this.frameNo - b.used <= 8 && (n === b.want || n === 0), rank).then((img) => {
            if (!img) throw new Error("no sheet");
            const t = this.texture(img, w, h, true);
            this.queue(rank, [t], () => {
              if (this.blocks.get(b.info.f) !== b) { t.dispose(); return; }
              s.t[n] = t;
              b.bytes += w * h * k * k * 5.4;
            });
          }).catch((e) => {
            const forget = () => { s.asked &= ~(1 << n); };
            if (e instanceof Stale) forget(); else this.again(`${b.info.f}/${i}/${n}`, forget);
          })
            .finally(() => { this.pending--; this.onTile(); });
        }
      }
      const m = b.mats[i];
      if (!m) return;
      // (else the nearest size there is: the finer first)
      const n = [want, want + 1, want + 2, want - 1, want - 2].find((j) => s.t[j]);
      m.uniforms.uSheet.value = n === undefined ? null : s.t[n]!;
      (m.uniforms.uSheetSize.value as THREE.Vector3).z = n === undefined ? 0 : SIZES[n].k;
    });
    return ok;
  }

  /** A block's rank in view: the nearer the middle of the screen, the sooner. */
  private nearness(view: View, b: BlockInfo): number {
    const O = this.idx.camera.origin_en, c = [0, 1, 2].map((k) => (b.lo[k] + b.hi[k]) / 2 + (k < 2 ? b.o[k] - O[k] : 0));
    const [x, y] = project(c[0], c[1], c[2], this.heading, this.idx.camera.frame, this.idx.camera.mpp);
    return NEAR_RANK + 10 * (1 - Math.min(1, 2 * Math.hypot(x - view.cx, y - view.cy) * view.scale / Math.hypot(this.W, this.H)));
  }

  private boxes = new WeakMap<BlockInfo[], Float64Array>();
  /** Which of a list's blocks lie in a box of the ground, in their order: a city has 40,000, and each picture asks several times. */
  private inBox(L: BlockInfo[], g: ArrayLike<number>): number[] {
    let B = this.boxes.get(L);
    if (!B) {
      const O = this.idx.camera.origin_en; B = new Float64Array(L.length * 4);
      L.forEach((b, i) => { const x = b.o[0] - O[0], y = b.o[1] - O[1]; B!.set([b.lo[0] + x, b.lo[1] + y, b.hi[0] + x, b.hi[1] + y], i * 4); });
      this.boxes.set(L, B);
    }
    const out: number[] = [], g0 = g[0], g1 = g[1], g2 = g[2], g3 = g[3];
    for (let i = 0, k = 0; k < B.length; i++, k += 4) if (!(B[k] > g2 || B[k + 2] < g0 || B[k + 1] > g3 || B[k + 3] < g1)) out.push(i);
    return out;
  }

  private wantedBlocks(view: View, off: Set<string>, cuts: Cut[], afar = this.afar(view)): BlockInfo[] {
    const W = (this.idx as WorldIndex).world, out: BlockInfo[] = [];
    const F = W.far && afar ? W.far : W, g = this.box2(view);
    const lists = [F.blocks, (F as WorldInfo["far"])?.more ?? [], off.has("trees") ? [] : F === W ? this.nearTrees() : this.bare ? F.trees.bare : F.trees.summer, ...cuts.map((c) => (c.lm as CutBlocks).blocks ?? [])];
    const O = this.idx.camera.origin_en;
    for (const L of lists) for (const i of this.inBox(L, g)) {
      const b = L[i], x = b.o[0] - O[0], y = b.o[1] - O[1];
      if (this.inView(view, [b.lo[0] + x, b.lo[1] + y, b.lo[2]], [b.hi[0] + x, b.hi[1] + y, b.hi[2]])) out.push(b);
    }
    return out;
  }

  /** The far blocks in view, asked for with a near view too: they are what stands in for its blocks. */
  private farBlocks(view: View, off: Set<string>, rank = FAR_RANK): Map<string, Block> {
    const F = this.world.far, out = new Map<string, Block>();
    if (!F || !this.shares || (rank === FAR_RANK && this.afar(view))) return out;
    const g = this.box2(view);
    for (const [kind, L] of [["b", F.blocks], ["t", off.has("trees") ? [] : this.bare ? F.trees.bare : F.trees.summer]] as const) for (const i of this.inBox(L, g)) {
      const b = L[i];
      out.set(`${kind}${Math.round(b.o[0] / FAR_M)}_${Math.round(b.o[1] / FAR_M)}`, this.block(b, rank));
    }
    return out;
  }
  /** The still picture's sharpness by this one's: how fine things are goes by the still one, or it would change with every move. */
  fine = 1;
  private finely(view: View): number { return view.scale * this.fine; }
  /** Whether the view is drawn as from afar: under the far view's own scale, or somewhat over it where so much of the city is in the
   *  window that its near blocks would be too many (a large window; a small device). */
  private afar(view: View): boolean {
    const F = this.world.far, s = this.finely(view);
    return !!F && (s < F.scale || (s < FAR_AT_MOST && this.W / view.scale * (this.H / view.scale) > NEAR_AREA));
  }
  /** Set once the page is open: from then on what lies round the view is fetched too, so that a drag finds it there. */
  get ahead() { return this.open_; }
  set ahead(on: boolean) { this.open_ = on; this.uploadMs = on ? UPLOAD_STILL_MS : UPLOAD_COVERED_MS; }
  /** Told by the page: while the map is moved a picture must be quick, at rest what arrives may take its time. */
  set moving(on: boolean) { if (this.open_) this.uploadMs = on ? UPLOAD_MS : UPLOAD_STILL_MS; }
  private open_ = false;
  /** What stands in, for a much wider view, whatever else is still to come: it is small, and a quick drag ends on it. */
  private fetchStandins(view: View, off: Set<string>, split: boolean | null) {
    if (!this.world.far || this.afar(view)) return;
    const z = Math.min(this.level(view) + STAND_IN, this.world.plan.levels);
    for (const [times, rank] of [[CLOSE, CLOSE_RANK], [FAR_AHEAD, ROUND_RANK]]) this.standinsOf({ ...view, scale: view.scale / times }, off, split, z, rank);
  }
  // (its ground is a few squares and covers much: soon)
  private standinsOf(wide: View, off: Set<string>, split: boolean | null, z: number, rank: number) {
    this.farBlocks(wide, off, rank);
    if (split !== null) for (const [k, name] of this.wantedGround(wide, z)) this.planTile(k, name, split, true, GROUND_RANK - 10);
  }
  /** What a move would show next, while there is little here: the room beyond (MB) is for where the reader has been, and fetching more
   *  while the map is dragged slowed the dragging by a quarter. */
  private fetchAhead(view: View, off: Set<string>, split: boolean) {
    const wide = { ...view, scale: view.scale / AHEAD };
    if (this.worldStats.groundMB < MB_LEAST.ground * 0.7) for (const [z, name] of this.wantedGround(wide, this.level(view))) this.planTile(z, name, split, true, AHEAD_RANK);
    if (this.worldStats.blocksMB < MB_LEAST.blocks * 0.7) for (const i of this.wantedBlocks(wide, off, [], this.afar(view))) this.sheetsOf(this.block(i, AHEAD_RANK), view);
  }
  /** Which of its squares a far block shows. */
  private standFor(b: Block, m: number[]) {
    for (const q of b.group.children) for (const mat of [(q as THREE.Mesh).material].flat() as THREE.RawShaderMaterial[]) mat.uniforms.uWait = { value: m };
  }
  /** Whether every place in view has something to show, if only its stand-in (as of the frame drawn last). */
  get whole(): boolean { return this.lacking === 0; }

  /** What the view shows that has not arrived. */
  override missing(view: View, off: Set<string>, cut?: string[]): number {
    const there = this.needTerrain(view);
    if (!this.terrain) return 1;
    const split = this.split(off);
    let n = (there ? 0 : 1) + this.treesLack(view, off);
    if (split !== null) for (const [z, name] of this.wantedGround(view)) if (this.planTile(z, name, split) === undefined) n++;
    for (const b of this.wantedBlocks(view, off, this.cutsOn({ off, cut }))) { const k = this.block(b, this.nearness(view, b)); if (!k.ready || !this.sheetsOf(k, view)) n++; }
    return n;
  }
  /** Whether the ground's layers are put together here (one is off): null when all of them are. */
  private split(off: Set<string>): boolean | null {
    const n = ["ground", "relief", "water", "transport"].filter((L) => off.has(L)).length;
    return n === 4 ? null : n > 0;
  }

  // -------------------------------------------------------------------------------------------- the G-pass
  override resize(w: number, h: number) {
    if (w === this.W && h === this.H && this.gbuf) return;
    super.resize(w, h);
    this.drawn = "";
  }
  private targets() {
    const gl = this.gl, W = this.W, H = this.H;
    if (this.rt && this.rt.width === W && this.rt.height === H) return;
    this.rt?.dispose();
    this.rt = new THREE.WebGLRenderTarget(W, H, { count: 3, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, generateMipmaps: false,
      depthTexture: new THREE.DepthTexture(W, H, THREE.UnsignedIntType) });
    this.three.resetState();
    this.three.initRenderTarget(this.rt);
    this.hand();
    if (this.kept) { gl.deleteFramebuffer(this.kept.fb); for (const t of [this.kept.albedo, this.kept.normal, this.kept.depth]) gl.deleteTexture(t); }
    const tex = (internal: number, format: number, type: number, w = W, h = H) => {
      const t = gl.createTexture()!;
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texImage2D(gl.TEXTURE_2D, 0, internal, w, h, 0, format, type, null);
      for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.NEAREST);
      for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
      return t;
    };
    const target = (colors: WebGLTexture[], depth: WebGLTexture | null) => {
      const fb = gl.createFramebuffer()!;
      gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
      colors.forEach((t, i) => gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0 + i, gl.TEXTURE_2D, t, 0));
      if (depth) gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, depth, 0);
      return fb;
    };
    const albedo = tex(gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE), normal = tex(gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE);
    const depth = tex(gl.DEPTH_COMPONENT24, gl.DEPTH_COMPONENT, gl.UNSIGNED_INT);
    this.kept = { fb: target([albedo, normal], depth), albedo, normal, depth };
    if (this.pick) { gl.deleteFramebuffer(this.pick.fb); this.pick.tex.forEach((t) => gl.deleteTexture(t)); gl.deleteBuffer(this.pick.buf); }
    if (this.reading) { gl.deleteSync(this.reading.sync); this.reading = null; }
    const w = Math.max(1, W >> 1), h = Math.max(1, H >> 1), pt = [0, 1].map(() => tex(gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, w, h)), buf = gl.createBuffer()!;
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, buf);
    gl.bufferData(gl.PIXEL_PACK_BUFFER, w * h * 8, gl.STREAM_READ);
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null);
    this.pick = { fb: target(pt, null), tex: pt, w, h, buf };
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }

  protected override drawMap(view: View, st: LightState, cuts: Cut[]) {
    this.seasonKnown = true;
    const gl = this.gl;
    this.targets();
    if (st.xray && this.tubes && (this.tubes.heading !== this.heading || this.tubes.tilt !== getTilt())) this.setTunnels(this.tubes.data);
    const offs = Object.keys(LAYER_ID).filter((L) => st.off.has(L)), split = this.split(st.off);
    // what is in view is asked for at every frame (it is what loads it, and what keeps it)
    const ground = this.terrain && split !== null ? this.wantedGround(view) : [];
    // (the ground's pictures need not wait for its heights to be asked for)
    if (!this.terrain && this.reach && split !== null) for (const [z, name] of this.wantedGround(view)) this.planTile(z, name, split);
    const far = this.farBlocks(view, st.off), near = this.wantedBlocks(view, st.off, cuts).map((i) => this.block(i, this.nearness(view, i)));
    // a block is drawn once its triangles and a picture of each of its sheets are there; until then its square of the far view is
    const kindOf = (b: Block) => (b.info.f.startsWith("cut-") || b.info.f.startsWith("x_") ? "" : b.info.f.startsWith("summer") || b.info.f.startsWith("bare") ? "t" : "b"), there = (b: Block) => b.ready && b.sheets.every((s) => s.t.some(Boolean));
    let lacking = (this.terrain ? 0 : 1) + this.treesLack(view, st.off);
    const blocks: Block[] = [], wait: Record<string, Map<string, [number, number]>> = {};
    if (far.size) for (const k of ["b", "t"]) wait[k] = waiting(near.filter((b) => kindOf(b) === k).map((b) => ({ o: b.info.o, there: there(b) })));
    for (const b of near) {
      const k = kindOf(b), at = squareOf(b.info.o), stand = k && far.get(k + at.far);
      if (stand && stand.ready && waits(wait[k].get(at.far), at.cell)) continue;
      blocks.push(b);
      if (!b.ready && !b.info.f.startsWith("x_")) lacking++;
      if (b.info.f.startsWith("far")) this.standFor(b, ALL);
    }
    const stands: string[] = [];
    for (const [key, b] of far) {
      const m = wait[key[0]].get(key.slice(1));
      if (!m || !b.ready) continue;
      this.standFor(b, m);
      blocks.push(b); stands.push(key + m.join());
    }
    let missing = (this.needTerrain(view) ? 0 : 1) + this.treesLack(view, st.off);
    const patches: THREE.Object3D[] = [];
    for (const [z, name, p] of ground) {
      const [tx, ty] = tileAt(name), mark = /[a-z]?$/.exec(name)![0], stand = Math.min(STAND_IN, this.world.plan.levels - z);
      let t: Tile | null | undefined;
      for (let d = 0; z + d <= this.world.plan.levels; d++) {
        t = this.planTile(z + d, `${tx >> d}_${ty >> d}${mark}`, split!, d === 0 || d === stand);
        if (!t) { if (d === 0) missing++; continue; }
        const k = 1 / 2 ** d, U = p.mat.uniforms;
        (U.uSub.value as THREE.Vector4).set((tx - ((tx >> d) << d)) * k, (ty - ((ty >> d) << d)) * k, k, k);
        U.uSplit.value = split ? 1 : 0;
        for (const n of ["uC", "uD", "uR", "uW", "uG", "uK"]) U[n].value = t.tex[n] ?? (split && (n === "uW" || n === "uG") ? this.nothing() : null);
        patches.push(p.mesh);
        break;
      }
    }
    for (const b of near) if (!b.ready || !this.sheetsOf(b, view)) missing++;
    if (split !== null) lacking += ground.length - patches.length;
    this.lacking = lacking;
    if (this.ahead) this.fetchStandins(view, st.off, split);
    if (this.ahead && !missing && split !== null) this.fetchAhead(view, st.off, split);
    this.stats.tilesMissing = missing; this.stats.tilesDrawn = patches.length + blocks.length;
    const key = [view.cx, view.cy, view.scale, this.W, this.H, this.heading, getTilt(), offs.join(), cuts.map((c) => c.key).join(), this.bare, this.version, stands.join(), placesOpen(st), st.terraces, st.day].join("|");
    if (key !== this.drawn) {
      this.drawn = key; this.moved = performance.now();
      this.setCamera(view);
      if (this.cropDay !== (st.day ?? 180)) { this.cropDay = st.day ?? 180; (this.crops.image.data as Float32Array).set(table(this.cropDay)); this.crops.needsUpdate = true; }
      (this.shared.uOpen.value as THREE.Vector2).set(placesOpen(st) ? 1 : 0, st.terraces === false ? 0 : 1);
      this.shared.uOff.value = offs.reduce((m, L) => m | (1 << LAYER_ID[L]), 0);
      const ids = cuts.flatMap((c) => c.lm.replaces_index).slice(0, 16), U = this.shared.uCutIdx.value as Float32Array;
      U.fill(-1); U.set(ids); this.shared.uCutN.value = ids.length;
      this.scene.clear();
      for (const m of patches) this.scene.add(m);
      const share = Math.max(0.12, Math.min(1, (this.finely(view) / TUFTS_ALL) ** 1.5));
      this.shared.uGrow.value = share ** -0.5;
      for (const b of blocks) if (b.ready) {
        this.scene.add(b.group);
        for (const m of b.group.children) {
          const g = (m as THREE.Mesh).geometry as THREE.InstancedBufferGeometry;
          if (g.userData.areas) m.visible = g.userData.areas.length > 0;
          if (g.userData.areas) g.setDrawRange(0, 3 * largerThan(g.userData.areas, TWIG_PX2 * (this.idx.camera.mpp / this.finely(view)) ** 2));
          if (g.isInstancedBufferGeometry) g.instanceCount = Math.ceil(g.userData.first + (b.info.t - g.userData.first) * share);
        }
      }
      this.three.resetState();
      this.three.info.reset();
      this.three.setRenderTarget(this.rt);
      this.three.render(this.scene, this.camera);
      this.three.setRenderTarget(null);
      this.hand();
      const I = this.three.info.render;
      Object.assign(this.worldStats, { triangles: I.triangles, calls: I.calls, blocks: blocks.length, mapDraws: this.worldStats.mapDraws + 1 });
      this.ink(view);
    }
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, this.kept.fb);
    gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, this.gbuf.fb);
    gl.depthMask(true);
    gl.readBuffer(gl.COLOR_ATTACHMENT0); gl.drawBuffers([gl.COLOR_ATTACHMENT0]);
    gl.blitFramebuffer(0, 0, this.W, this.H, 0, 0, this.W, this.H, gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT, gl.NEAREST);
    gl.readBuffer(gl.COLOR_ATTACHMENT1); gl.drawBuffers([gl.NONE, gl.COLOR_ATTACHMENT1]);
    gl.blitFramebuffer(0, 0, this.W, this.H, 0, 0, this.W, this.H, gl.COLOR_BUFFER_BIT, gl.NEAREST);
    gl.readBuffer(gl.COLOR_ATTACHMENT0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.gbuf.fb);
    gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
    gl.viewport(0, 0, this.W, this.H);
  }
  private none: THREE.Texture | null = null;
  private nothing(): THREE.Texture { return this.none ??= this.texture(new Uint8Array(4), 1, 1, false); }

  /** The drawn lines (INK_FS), from three.js's target into the kept one. */
  private ink(view: View) {
    const gl = this.gl, p = this.inkProg, T = this.rt.textures;
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.kept.fb);
    gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
    gl.viewport(0, 0, this.W, this.H);
    gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.ALWAYS); gl.depthMask(true);
    gl.useProgram(p.p);
    this.setView(p, view); this.setCam(p); this.bindQuad(p);
    [T[0], T[1], T[2], this.rt.depthTexture!].forEach((t, i) => {
      gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, this.raw(t)); p.i(["uAlbedo", "uNormal", "uId", "uDepth"][i], i);
    });
    const ink = this.idx.palette.ink.line_soft?.rgb ?? [48, 40, 36];
    p.f("uInk", ink[0] / 255, ink[1] / 255, ink[2] / 255);
    p.f("uInkK", this.world.ink, view.scale);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    gl.depthFunc(gl.LEQUAL); gl.disable(gl.DEPTH_TEST);
  }

  override render(...a: Parameters<Compositor["render"]>) {
    super.render(...a);
    this.readBack(a[0]);
  }

  /** The page is hidden: what is kept beyond the least is given back. */
  giveBack() {
    for (const k of this.terrains.keys()) if (k !== this.terrain?.key) this.terrains.delete(k);
    this.evict(MB_LEAST); this.three.getContext().flush();
  }

  /** What is longest out of view goes first, and before it what was only fetched ahead and never looked at. */
  protected override evict(most = MB) {
    const drop = <T extends { used: number; seen: number; bytes: number }>(m: Map<string, T>, mb: number, free: (t: T) => void) => {
      let held = 0;
      for (const t of m.values()) held += t.bytes;
      if (held > mb * 1e6) for (const [k, t] of [...m].filter(([, v]) => this.frameNo - v.used > 8).sort((x, y) => x[1].seen - y[1].seen || x[1].used - y[1].used)) {
        if (held <= mb * 1e6) break;
        free(t); m.delete(k); held -= t.bytes;
      }
      return held / 1e6;
    };
    this.worldStats.groundMB = drop(this.planTiles, most.ground, (t) => Object.values(t.tex).forEach((x) => x.dispose()));
    // sheets finer than the view asks for go first
    let held = 0;
    for (const b of this.blocks.values()) held += b.bytes;
    if (held > most.blocks * 1e6) for (const b of this.blocks.values()) b.sheets.forEach((s, i) => {
      for (let n = b.want + 1; n < SIZES.length; n++) if (s.t[n] && s.t[b.want]) {
        s.t[n]!.dispose(); s.t[n] = undefined; s.asked &= ~(1 << n);
        const [w, h] = b.info.sheets[i];
        b.bytes -= w * h * SIZES[n].k ** 2 * 5.4;
      }
    });
    this.worldStats.blocksMB = drop(this.blocks, most.blocks, (b) => {
      this.scene.remove(b.group);
      for (const m of b.group.children) (m as THREE.Mesh).geometry.dispose();
      b.mats.forEach((m) => m.dispose());
      for (const s of b.sheets) s.t.forEach((t) => t?.dispose());
    });
    this.stats.tilesMB = this.worldStats.groundMB + this.worldStats.blocksMB;
    if (this.patches.size > 1500) for (const [k, p] of this.patches) if (this.frameNo - p.used > 60) { p.mat.dispose(); this.patches.delete(k); }
  }

  // -------------------------------------------------------------------------------------------- what is where
  /** Whether what the pointer and the labels ask is of the frame drawn last. */
  get seenNow(): boolean { return this.seenFor === this.drawn; }

  private readBack(view: View) {
    const gl = this.gl, P = this.pick;
    if (!P || !this.kept) return;
    if (this.reading) { this.collect(); return; }
    if (this.seenNow || performance.now() - this.moved < REST_MS) return;
    const p = this.pickProg;
    gl.bindFramebuffer(gl.FRAMEBUFFER, P.fb);
    gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
    gl.viewport(0, 0, P.w, P.h);
    gl.disable(gl.DEPTH_TEST); gl.disable(gl.BLEND);
    gl.useProgram(p.p);
    this.bindQuad(p);
    [this.rt.textures[2], this.rt.depthTexture!].forEach((t, i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, this.raw(t)); p.i(["uId", "uDepth"][i], i); });
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, P.buf);
    gl.readBuffer(gl.COLOR_ATTACHMENT0); gl.readPixels(0, 0, P.w, P.h, gl.RGBA, gl.UNSIGNED_BYTE, 0);
    gl.readBuffer(gl.COLOR_ATTACHMENT1); gl.readPixels(0, 0, P.w, P.h, gl.RGBA, gl.UNSIGNED_BYTE, P.w * P.h * 4);
    gl.readBuffer(gl.COLOR_ATTACHMENT0);
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, this.W, this.H);
    this.reading = { sync: gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0)!, key: this.drawn,
      seen: { id: new Uint8Array(0), depth: new Uint8Array(0), w: P.w, h: P.h, view: { ...view }, W: this.W, H: this.H, heading: this.heading, tilt: getTilt(),
        range: [this.idx.depth_cm[0] / 100, this.idx.depth_cm[1] / 100] } };
    gl.flush();
  }
  /** Take the reading if the GPU has it. Called each frame of the page's loop too: a still map draws none. */
  collect() {
    const gl = this.gl, R = this.reading, P = this.pick;
    if (!R || !P) return;
    const s = gl.clientWaitSync(R.sync, 0, 0);
    if (s === gl.TIMEOUT_EXPIRED) return;
    gl.deleteSync(R.sync); this.reading = null;
    const n = P.w * P.h * 4;
    R.seen.id = new Uint8Array(n); R.seen.depth = new Uint8Array(n);
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, P.buf);
    gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, R.seen.id);
    gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, n, R.seen.depth);
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null);
    this.seen = R.seen; this.seenFor = R.key;
    this.onSeen();
  }
  /** A reading is owed at t: the page keeps asking for frames until it is there (not while the map still changes). */
  owed(t: number): boolean { return !this.seenNow && (!!this.reading || t - this.moved >= REST_MS); }

  /** What is at a map pixel, as today's viewer has it from its tiles: the depth (m), the number and class. */
  at(mx: number, my: number): { depth: number; id: number } | null {
    const S = this.seen;
    if (!S || S.heading !== this.heading || S.tilt !== getTilt()) return null;
    const x = Math.floor(((mx - S.view.cx) * S.view.scale + S.W / 2) / 2), y = Math.floor((S.H / 2 - (my - S.view.cy) * S.view.scale) / 2);
    if (x < 0 || y < 0 || x >= S.w || y >= S.h) return null;
    const o = (y * S.w + x) * 4, D = S.depth, v = D[o] + D[o + 1] * 256 + D[o + 2] * 65536;
    if (v >= 16777215) return { depth: Infinity, id: 0 };
    let cls = S.id[o + 2], obj = S.id[o] + S.id[o + 1] * 256;
    if (cls === 18) obj = 0;                       // (a tree's number is its tuft's)
    if (cls >= 40) cls = 11;                       // the inside of a building cut open
    return { depth: S.range[0] + v / 16777215 * (S.range[1] - S.range[0]), id: ((obj << 8) | cls) >>> 0 };
  }

  // -------------------------------------------------------------------------------------------- the tunnels
  override setTunnels(data: TunnelsData) {
    this.tubes = { data, heading: this.heading, tilt: getTilt() };
    super.setTunnels(data);
    if (this.tun) this.tun.range = this.idx.depth_cm;
  }
}
