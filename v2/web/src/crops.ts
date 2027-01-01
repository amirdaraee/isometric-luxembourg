// What grows on the fields, by the day of the year (v2/docs/specs/extras.md rule 18): each crop's colour, its height and its rows, and the work done on it.
// The order of the crops is v2/three/extras/farms.py CROPS.
export const CROPS = ["wheat", "barley", "oats", "maize", "rape", "clover", "potatoes", "beans", "hay", "pasture"] as const;
export type Crop = (typeof CROPS)[number];
export const PHASES = 8;
type RGB = [number, number, number];
/** From a day on: the colour on top, the colour between the rows, its height (m), from row to row (m), how strong the rows are. Between two days it changes evenly. */
type Stage = [day: number, top: RGB, gap: RGB, high: number, row: number, rows: number];

const SOIL: RGB = [150, 106, 72], DARK: RGB = [112, 76, 52], FINE: RGB = [174, 130, 90];
const YOUNG: RGB = [124, 176, 60], GREEN: RGB = [84, 158, 54], DEEP: RGB = [62, 126, 48], RIPE: RGB = [240, 192, 78], STRAW: RGB = [238, 206, 120], STUBBLE: RGB = [222, 184, 100];
const MEADOW: RGB = [128, 184, 62], GRASS: RGB = [104, 168, 56], MOWN: RGB = [190, 204, 96], WINTER: RGB = [122, 148, 76];

/** A cereal: green over winter or sown in spring, gold, cut on day `cut`, stubble, ploughed, sown again. */
function cereal(cut: number, gold: RGB, plough: number, sow: number, spring = 0): Stage[] {
  const first: Stage[] = spring ? [[1, WINTER, SOIL, 0.1, 2, 0.3], [spring - 14, WINTER, SOIL, 0.1, 2, 0.3], [spring - 13, SOIL, DARK, 0, 2.4, 0.9], [spring, FINE, SOIL, 0, 1.2, 0.5], [spring + 22, YOUNG, FINE, 0.1, 1.2, 0.7]]
    : [[1, WINTER, SOIL, 0.08, 1.2, 0.6], [70, [112, 158, 66], SOIL, 0.1, 1.2, 0.5], [95, GREEN, SOIL, 0.22, 1.2, 0.3]];
  return [...first, [cut - 62, GREEN, DEEP, 0.75, 1.2, 0.25], [cut - 38, [136, 176, 76], GREEN, 0.9, 1.2, 0.2], [cut - 18, [214, 190, 88], [176, 168, 72], 0.9, 1.2, 0.22], [cut - 7, gold, [212, 158, 62], 0.85, 1.2, 0.25], [cut - 0.5, gold, [212, 158, 62], 0.85, 1.2, 0.25],
    [cut + 0.5, STRAW, STUBBLE, 0.12, 3.4, 0.8], [cut + 4, STUBBLE, [206, 166, 88], 0.1, 1.5, 0.5], [plough - 1, [206, 180, 104], [178, 156, 84], 0.1, 1.5, 0.45], [plough + 1, SOIL, DARK, 0, 2.4, 0.95], [sow - 1, SOIL, DARK, 0, 2.4, 0.8], [sow + 1, FINE, SOIL, 0, 1.2, 0.5],
    [sow + 24, [132, 166, 76], FINE, 0.06, 1.2, 0.7], [366, WINTER, SOIL, 0.08, 1.2, 0.6]];
}
/** Grass cut on these days: pale, then green again. */
function cuts(days: number[], tall: number, top: RGB): Stage[] {
  const out: Stage[] = [[1, WINTER, [110, 134, 68], 0.06, 5, 0.12], [75, WINTER, [110, 134, 68], 0.06, 5, 0.12], [105, GRASS, DEEP, 0.15, 5, 0.1]];
  for (const d of days) out.push([d - 6, top, GRASS, tall, 5, 0.12], [d - 0.5, top, GRASS, tall, 5, 0.12], [d + 0.5, MOWN, [150, 170, 70], 0.06, 3.6, 0.7], [d + 4, MOWN, [170, 190, 84], 0.05, 3.6, 0.35], [d + 18, GRASS, MEADOW, 0.1, 5, 0.12]);
  return [...out, [300, GRASS, MEADOW, 0.1, 5, 0.12], [345, WINTER, [110, 134, 68], 0.06, 5, 0.12], [366, WINTER, [110, 134, 68], 0.06, 5, 0.12]];
}

export const LOOK: Record<Crop, Stage[]> = {
  wheat: cereal(203, RIPE, 262, 284), barley: cereal(177, [244, 208, 112], 240, 268), oats: cereal(212, [236, 200, 112], 300, 312, 82),
  maize: [[1, [150, 142, 84], SOIL, 0.1, 2, 0.5], [104, [150, 142, 84], SOIL, 0.1, 2, 0.5], [106, SOIL, DARK, 0, 2.4, 0.95], [119, FINE, SOIL, 0, 1.6, 0.6], [140, YOUNG, FINE, 0.15, 1.6, 0.95], [168, GREEN, SOIL, 0.9, 1.6, 0.8], [196, DEEP, [44, 92, 36], 2.3, 1.6, 0.6],
    [215, [122, 158, 62], DEEP, 2.6, 1.6, 0.6], [245, [150, 166, 70], DEEP, 2.6, 1.6, 0.6], [266, [204, 176, 88], [132, 124, 58], 2.5, 1.6, 0.6], [268.5, [204, 176, 88], [132, 124, 58], 2.5, 1.6, 0.6], [269.5, [208, 178, 108], SOIL, 0.14, 1.6, 0.9],
    [289, [190, 162, 100], SOIL, 0.12, 1.6, 0.8], [291, SOIL, DARK, 0, 2.4, 0.95], [310, FINE, SOIL, 0, 1.2, 0.5], [366, [150, 142, 84], SOIL, 0.1, 2, 0.5]],
  rape: [[1, [92, 138, 76], SOIL, 0.18, 1.4, 0.35], [75, [92, 146, 72], SOIL, 0.25, 1.4, 0.3], [102, [112, 166, 60], DEEP, 0.9, 1.4, 0.2], [113, [226, 212, 48], [150, 178, 50], 1.25, 1.4, 0.2], [119, [255, 226, 28], [236, 200, 24], 1.35, 1.4, 0.16],
    [134, [255, 226, 28], [236, 200, 24], 1.35, 1.4, 0.16], [143, [160, 184, 70], GREEN, 1.35, 1.4, 0.15], [175, [176, 166, 88], [140, 132, 64], 1.2, 1.4, 0.2], [193, [196, 160, 92], [150, 116, 64], 1.1, 1.4, 0.2], [198.5, [196, 160, 92], [150, 116, 64], 1.1, 1.4, 0.2],
    [199.5, [214, 184, 120], [178, 144, 90], 0.15, 3.4, 0.7], [229, [180, 176, 96], SOIL, 0.1, 1.5, 0.4], [231, SOIL, DARK, 0, 2.4, 0.9], [239, FINE, SOIL, 0, 1.4, 0.5], [262, YOUNG, FINE, 0.12, 1.4, 0.6], [300, [92, 146, 72], SOIL, 0.2, 1.4, 0.35], [366, [92, 138, 76], SOIL, 0.18, 1.4, 0.35]],
  clover: cuts([138, 182, 228], 0.45, [112, 180, 66]),
  potatoes: [[1, SOIL, DARK, 0, 2.4, 0.8], [104, SOIL, DARK, 0, 2.4, 0.8], [112, FINE, DARK, 0.1, 1.8, 1], [142, FINE, DARK, 0.15, 1.8, 1], [165, GREEN, DARK, 0.45, 1.8, 0.85], [205, DEEP, SOIL, 0.55, 1.8, 0.6], [240, [160, 156, 78], SOIL, 0.35, 1.8, 0.8], [256, [172, 140, 92], DARK, 0.15, 1.8, 0.9],
    [257.5, FINE, SOIL, 0, 1.8, 0.5], [290, FINE, SOIL, 0, 1.2, 0.5], [320, WINTER, SOIL, 0.06, 1.2, 0.5], [366, SOIL, DARK, 0, 2.4, 0.8]],
  beans: cereal(226, [170, 132, 84], 280, 296, 78),
  hay: cuts([156, 214], 0.55, [156, 190, 78]),
  pasture: [[1, WINTER, [112, 136, 70], 0.04, 6, 0.05], [80, WINTER, [112, 136, 70], 0.04, 6, 0.05], [110, GRASS, MEADOW, 0.1, 6, 0.06], [170, [116, 172, 60], MEADOW, 0.1, 6, 0.06], [225, [140, 174, 72], MEADOW, 0.08, 6, 0.06], [290, GRASS, MEADOW, 0.08, 6, 0.06], [345, WINTER, [112, 136, 70], 0.04, 6, 0.05], [366, WINTER, [112, 136, 70], 0.04, 6, 0.05]],
};

/** Farmers do not all start on one day: up to a week before or after. */
export const late = (phase: number) => (phase - (PHASES - 1) / 2) * 2;

/** A crop on a day (1 to 366, parts of a day too): colours 0 to 255. */
export function look(crop: Crop, day: number): { top: RGB; gap: RGB; high: number; row: number; rows: number } {
  const S = LOOK[crop], d = Math.min(366, Math.max(1, day));
  let i = 0;
  while (i < S.length - 2 && S[i + 1][0] <= d) i++;
  const a = S[i], b = S[i + 1], t = Math.min(1, Math.max(0, (d - a[0]) / Math.max(b[0] - a[0], 1e-6))), mix = (x: number, y: number) => x + (y - x) * t;
  const rgb = (x: RGB, y: RGB) => x.map((v, k) => mix(v, y[k])) as RGB;
  return { top: rgb(a[1], b[1]), gap: rgb(a[2], b[2]), high: mix(a[3], b[3]), row: t < 0.5 ? a[4] : b[4], rows: mix(a[5], b[5]) };
}

/** All crops at each pace, as the shaders read them: three rows of (crop * PHASES + phase) texels, top and height, gap and row, strength. */
export function table(day: number): Float32Array {
  const w = CROPS.length * PHASES, out = new Float32Array(w * 3 * 4);
  CROPS.forEach((c, k) => {
    for (let p = 0; p < PHASES; p++) {
      const s = look(c, day - late(p)), i = k * PHASES + p;
      out.set([...s.top.map((v) => v / 255), s.high], i * 4); out.set([...s.gap.map((v) => v / 255), s.row], (w + i) * 4); out.set([s.rows, 0, 0, 0], (2 * w + i) * 4);
    }
  });
  return out;
}

export type Work = "combine" | "forage" | "baler" | "plough" | "drill" | "mower" | "sprayer";
const AT: [Crop, Work, from: number, to: number][] = [
  ["wheat", "combine", 201.5, 204.5], ["barley", "combine", 175.5, 178.5], ["oats", "combine", 210.5, 213.5], ["beans", "combine", 224.5, 227.5], ["rape", "combine", 197.5, 200.5], ["maize", "forage", 267, 271],
  ["wheat", "baler", 204.5, 206.5], ["barley", "baler", 178.5, 180.5], ["oats", "baler", 213.5, 215.5], ["hay", "baler", 158.5, 161], ["hay", "baler", 216.5, 219], ["clover", "baler", 140, 142], ["clover", "baler", 184, 186],
  ["hay", "mower", 155, 157.5], ["hay", "mower", 213, 215.5], ["clover", "mower", 137, 139.5], ["clover", "mower", 181, 183.5], ["clover", "mower", 227, 229.5],
  ["wheat", "plough", 260, 264], ["barley", "plough", 238, 242], ["oats", "plough", 298, 302], ["maize", "plough", 102, 107], ["maize", "plough", 288, 293], ["rape", "plough", 228, 232], ["beans", "plough", 278, 282], ["potatoes", "plough", 100, 105],
  ["wheat", "drill", 282, 286], ["barley", "drill", 266, 270], ["oats", "drill", 80, 84], ["maize", "drill", 117, 121], ["rape", "drill", 237, 241], ["beans", "drill", 76, 80], ["potatoes", "drill", 110, 114], ["potatoes", "forage", 255, 259],
  ["wheat", "sprayer", 108, 118], ["barley", "sprayer", 100, 108], ["potatoes", "sprayer", 170, 190],
];
/** What is done on a field that day, if anything. */
export function work(crop: Crop, phase: number, day: number): Work | null {
  const d = day - late(phase);
  return AT.find(([c, , a, b]) => c === crop && d >= a && d < b)?.[1] ?? null;
}
const BALES: [Crop, number, number][] = [["wheat", 205.5, 219], ["barley", 179.5, 192], ["oats", 214.5, 228], ["hay", 160, 168], ["hay", 218, 226], ["clover", 141, 146], ["clover", 185, 190]];
/** Do bales lie on it? 1: of straw or hay, 2: wrapped (the young grass's). */
export function bales(crop: Crop, phase: number, day: number): 0 | 1 | 2 {
  const d = day - late(phase);
  return BALES.some(([c, a, b]) => c === crop && d >= a && d < b) ? (crop === "clover" ? 2 : 1) : 0;
}
/** Are the cattle out? From mid-April to early November. */
export const grazing = (crop: Crop, day: number) => crop === "pasture" && day >= 105 && day < 312;

/** The day of the year of a date (its local day), with the hour as its part. */
export function dayOf(month: number, day: number, hour = 12): number {
  return [0, 31, 60, 91, 121, 152, 182, 213, 244, 274, 305, 335][month - 1] + day + hour / 24;
}
