// What a visitor can look for (v2/docs/specs/visitor-page.md rule 2): the map's own names, each once, found without accents or capitals.

export interface Found { name: string; what: string; e: number; n: number; z: number; slug?: string; rank: number; also?: string }
export interface Named { name: string; cat: string; src: string; prio: number; slug?: string | null; e?: number; n?: number; z?: number }
/** A row of the extras' places.json: kind, name, east, north, and which way it looks. */
export type PlaceRow = [string, string, number, number, number, number];

const WHAT: Record<string, string> = { street: "Street", quarter: "Quarter", landmark: "Landmark", history: "History", culture: "Culture", park: "Park", transport: "Transport",
  church: "Church", fortification: "Fortification", bridge: "Bridge", education: "School or university", government: "Government", "eu-institution": "European institution", square: "Square",
  sport: "Sport", viewpoint: "Viewpoint", modern: "Modern building", religion: "Place of worship" };
const PLACE: Record<string, string> = { petrol: "Petrol station", public: "Public place", garden: "Garden", sign: "Building" };
/** A sign's capitals as a name is written: STADE DE LUXEMBOURG is Stade de Luxembourg, CGDIS stays. */
const asName = (s: string): string => s.length > 6 && s === s.toUpperCase() ? s.toLowerCase().replace(/(^|[\s-])(?!de |du |des |la |le |les |et |d')(\p{L})/gu, (_, a: string, b: string) => a + b.toUpperCase()) : s;

/** As it is compared: small letters, no accents, one space for anything else. */
export const plain = (s: string): string => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/ß/g, "ss").replace(/œ/g, "oe").replace(/[^a-z0-9]+/g, " ").trim();

/** Every name once: a landmark's before a small place's, and one street's pieces as one. */
export function gather(labels: Named[], places: PlaceRow[] = [], local: Record<string, string> = {}): Found[] {
  const at = labels.filter((l) => l.e !== undefined && l.n !== undefined && l.z !== undefined);
  const all: Found[] = at.filter((l) => l.name.trim().length > 2 && !/^[A-Z]{1,3}\d{2,}$/.test(l.name.trim())).map((l) => ({ name: l.name, what: WHAT[l.cat] ?? "Place", e: l.e!, n: l.n!, z: l.z!,
    ...(l.slug ? { slug: l.slug, ...(local[l.slug] ? { also: local[l.slug] } : {}) } : {}), rank: l.src === "landmark" ? 0 : l.src === "quarter" ? 1 : l.cat === "street" ? 2 : 3 }));
  for (const [kind, name, e, n] of places) {
    if (!PLACE[kind] || !name) continue;
    let z = 300, near = Infinity;                       // (the nearest name's height: these rows have none)
    for (const l of at) { const d = (l.e! - e) ** 2 + (l.n! - n) ** 2; if (d < near) { near = d; z = l.z!; } }
    all.push({ name: asName(name), what: PLACE[kind], e, n, z, rank: 3 });
  }
  all.sort((a, b) => a.rank - b.rank);
  const seen = new Map<string, Found[]>(), out: Found[] = [];
  for (const f of all) {
    const k = plain(f.name), same = seen.get(k) ?? [];
    if (!k || same.some((g) => Math.hypot(g.e - f.e, g.n - f.n) < (f.what === "Street" ? 3000 : 400))) continue;
    same.push(f); seen.set(k, same); out.push(f);
  }
  return out;
}

/** The names that answer a question, the best first: those that begin with it, then a word that does, then all its words anywhere. */
export function search(all: Found[], asked: string, most = 7): Found[] {
  const q = plain(asked);
  if (!q) return [];
  const words = q.split(" "), got: [number, Found][] = [];
  for (const f of all) {
    let best = Infinity;
    for (const [i, text] of [f.name, f.also ?? ""].entries()) {
      const t = plain(text);
      if (!t) continue;
      const s = t === q ? 0 : t.startsWith(q) ? 1 : ` ${t}`.includes(` ${q}`) ? 2 : words.every((w) => ` ${t}`.includes(` ${w}`)) ? 3 : q.length > 2 && words.every((w) => t.includes(w)) ? 4 : Infinity;
      best = Math.min(best, s + i * 0.5);
    }
    if (best < Infinity) got.push([best * 10 + f.rank, f]);
  }
  return got.sort((a, b) => a[0] - b[0] || a[1].name.length - b[1].name.length || a[1].name.localeCompare(b[1].name)).slice(0, most).map((g) => g[1]);
}
