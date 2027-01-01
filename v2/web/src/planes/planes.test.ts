import { strict as assert } from "node:assert";
import { test } from "node:test";
import { metres, ofFindel, Sky, wait, type Heard, type Plane } from "./findel.ts";
import { look, onward, Planes } from "./fly.ts";
import { joined } from "../signals.ts";

const near = (a: number, b: number, d: number) => assert.ok(Math.abs(a - b) <= d, `${a} is not ${b} (within ${d})`);
/** Six kilometres out on the way in to runway 06, 3 degrees down. */
const landing: Heard = { hex: "4d0101", flight: "CLX7PK  ", t: "B748", category: "A5", lat: 49.593, lon: 6.117, alt_geom: 2400, alt_baro: 2200, gs: 150, track: 59, geom_rate: -800, seen_pos: 1 };

test("latitude and longitude become the map's metres", () => {
  const [e, n] = metres(49.6266, 6.2115);                 // PROJ's own: 83133.985, 76888.441
  near(e, 83133.985, 0.05); near(n, 76888.441, 0.05);
});

test("only what lands at Findel or leaves it is shown", () => {
  const p = ofFindel(landing)!;
  assert.equal(p.way, "in"); assert.equal(p.name, "CLX7PK"); near(p.z, 684, 1); near(p.v, 77.2, 0.1); near(p.climb, -4.06, 0.01);
  assert.equal(ofFindel({ ...landing, track: 239, geom_rate: 1800 })!.way, "out");
  assert.equal(ofFindel({ ...landing, alt_geom: 36000, alt_baro: 36000, geom_rate: 0 }), null, "one that passes high over");
  assert.equal(ofFindel({ ...landing, alt_geom: 9000, track: 239, geom_rate: 0 }), null, "one that passes");
  assert.equal(ofFindel({ ...landing, category: "A1" }), null, "a light aircraft");
  assert.equal(ofFindel({ ...landing, category: "A7" }), null, "a helicopter");
  assert.equal(ofFindel({ ...landing, lat: 49.2, lon: 6.1 }), null, "one of another airport");
  assert.equal(ofFindel({ ...landing, alt_baro: "ground", alt_geom: undefined, gs: 0 }), null, "one that stands");
  assert.equal(ofFindel({ ...landing, lat: undefined }), null);
  assert.equal(ofFindel({ ...landing, track: 150, geom_rate: 0 }, "in")!.way, "in", "one known to land stays so as it turns");
});

test("the feed's questions last the day", () => {
  assert.equal(wait(true, 400, 40000), 10); assert.equal(wait(false, 400, 20000), 60);
  assert.ok(wait(true, 50, 40000) > 60); assert.equal(wait(true, 1, 3000), 3000);
});

test("all who look share one answer, and nothing is asked before its time", async () => {
  let t = 1e6, asked = 0, fail = false;
  const sky = new Sky(async () => { asked++; if (fail) throw new Error("no line"); return new Response(JSON.stringify({ ac: [landing] }), { headers: { "x-ratelimit-remaining": "400", "x-ratelimit-reset": "4000" } }); }, () => t);
  const [a, b] = await Promise.all([sky.now(), sky.now()]);
  assert.equal(asked, 1); assert.equal(a.planes.length, 1); assert.deepEqual(a, b); assert.equal(a.next, 10);
  t += 6000; near((await sky.now()).planes[0].age, 7, 0.01); assert.equal(asked, 1);
  fail = true; t += 5000; assert.equal((await sky.now()).planes.length, 1, "without an answer, what was heard stays a while"); assert.equal(asked, 2);
  t += 90_000; assert.equal((await sky.now()).planes.length, 0, "and is gone when it is too old");
});

test("a service put away and woken again does not ask before its time", async () => {
  let asked = 0, kept = "";
  const ask = async () => { asked++; return new Response(JSON.stringify({ ac: [landing] })); }, a = new Sky(ask, () => 5000), b = new Sky(ask, () => 9000);
  a.keep = (s) => { kept = s; }; await a.now(); b.load(kept);
  assert.equal((await b.now()).planes.length, 1); assert.equal(asked, 1);
});

test("a plane goes on as it was heard to, in a bend too, and never under the field", () => {
  const p = { ...ofFindel(landing)!, age: 0 };
  const a = onward(p, 10); near(Math.hypot(a.e - p.e, a.n - p.n), 772, 1); near(a.z, p.z - 40.6, 0.2);
  const b = onward({ ...p, track: 0, turn: 3, e: 0, n: 0 }, 10), r = p.v / (3 * Math.PI / 180);
  near(b.e, r * (1 - Math.cos(Math.PI / 6)), 0.1); near(b.n, r / 2, 0.1);
  assert.equal(onward({ ...p, z: 380 }, 30).z, 376);
});

test("Cargolux and Luxair have their own planes; others a plain one like theirs", () => {
  assert.deepEqual(look("CLX7PK", "B748"), ["plane_b748_cargolux", 1]); assert.equal(look("LGL83K", "DH8D")[0], "plane_dh8d_luxair"); assert.equal(look("LGL1", "B738")[0], "plane_b738_luxair");
  assert.equal(look("RYR1", "B738")[0], "plane_b738"); assert.equal(look("QTR8", "B77L")[0], "plane_wide"); assert.equal(look("LGL9", "A332")[0], "plane_wide"); assert.equal(look("X", "")[0], "plane_b738");
});

test("an answer that differs is met without a jump, and the picture keeps its place", () => {
  const P = new Planes([{ kind: "plane_b748_cargolux", size: [76.3, 68.4, 20] } as never]), fwd: [number, number, number] = [-Math.sqrt(0.375), Math.sqrt(0.375), -0.5], sun: [number, number, number] = [0.5, -0.5, 0.707];
  const p: Plane = { ...ofFindel(landing)!, age: 0 };
  P.take([p], 0); P.update(5000, [74000, 70000], fwd, -9000, sun);
  const was = P.now[0], i = P.inst.slice(0, 3), s = [was.e - 74000, was.n - 70000, was.z + 4];
  near(i[0] * fwd[0] + i[1] * fwd[1] + i[2] * fwd[2], -9000, 1);                         // at the near end of the depth
  near((i[0] - s[0]) / fwd[0], (i[2] - s[2]) / fwd[2], 0.05);                            // and moved along the look only
  P.take([{ ...p, e: p.e + 300, age: 5 }], 5000); P.update(5000, [74000, 70000], fwd, -9000, sun); near(P.now[0].e, was.e, 0.5);
  P.update(20000, [74000, 70000], fwd, -9000, sun); near(P.now[0].e, onward({ ...p, e: p.e + 300 }, 20).e, 3);
  assert.equal(P.casts.length, 32); near(P.casts[2], 420, 0.01);
  const all = joined(P, { count: 1, inst: new Float32Array([1, 2, 3, 4]), size: new Float32Array([4, 2, 1, 0]), model: new Uint8Array([0]), tint: new Float32Array(4) })!;
  assert.equal(all.count, 2); assert.equal(all.size[0], 0); assert.equal(all.size[4], 4); assert.deepEqual([...all.inst.slice(4)], [1, 2, 3, 4]);
  P.update(90_000, [74000, 70000], fwd, -9000, sun); assert.equal(P.count, 0);
});
