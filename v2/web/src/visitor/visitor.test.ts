import { strict as assert } from "node:assert";
import { test } from "node:test";
import { gather, plain, search, type Named } from "./search.ts";
import { clock, heightIn, partOfDay, riseSet, skyColour } from "./sky.ts";
import { sunPosition } from "../sun.ts";

const L = (name: string, cat: string, src: string, e = 0, n = 0, slug?: string): Named => ({ name, cat, src, prio: 1, e, n, z: 300, slug });
const all = gather([L("Place d'Armes", "square", "place", 10), L("Place d'Armes", "square", "landmark", 0, 0, "place-d-armes"), L("Rue de l'Église", "street", "osm"), L("Rue de l'Église", "street", "osm", 900),
  L("Église Saint-Michel", "church", "landmark", 500, 0, "st-michael"), L("LB004", "history", "place"), L("Gare", "quarter", "quarter", 2000)], [["petrol", "SHELL", 50, 50, 1, 0], ["signal", "x", 0, 0, 1, 0], ["sign", "STADE DE LUXEMBOURG", 90, 90, 1, 0]], { "st-michael": "Kierch St. Michel" });

test("every name once, the landmark's own first", () => {
  assert.equal(all.length, 6); assert.equal(search(all, "stade")[0].name, "Stade de Luxembourg"); assert.equal(all.find((f) => f.name === "Place d'Armes")!.slug, "place-d-armes"); assert.ok(!all.some((f) => f.name === "LB004"));
});
test("found without accents, by any word, and by the local name", () => {
  assert.equal(plain("  L'Église  "), "l eglise");
  assert.equal(search(all, "eglise")[0].name, "Église Saint-Michel"); assert.equal(search(all, "eglise").length, 2);
  assert.equal(search(all, "armes")[0].name, "Place d'Armes"); assert.equal(search(all, "kierch")[0].slug, "st-michael"); assert.deepEqual(search(all, "zzz"), []); assert.deepEqual(search(all, " "), []);
});
test("the strip is the day's own sky", () => {
  const on = (iso: string) => (h: number) => sunPosition(new Date(Date.parse(iso) + h * 36e5)).el;
  const [a, b] = riseSet(on("2026-12-21T00:00:00+01:00")), [c, d] = riseSet(on("2026-06-21T00:00:00+02:00"));
  assert.ok(Math.abs(a - 8.5) < 0.2 && Math.abs(b - 16.6) < 0.2, `${a} ${b}`); assert.ok(Math.abs(c - 5.5) < 0.2 && Math.abs(d - 21.7) < 0.2, `${c} ${d}`);
  assert.notEqual(skyColour(-20), skyColour(40)); assert.ok(heightIn(60) > heightIn(15) && heightIn(15) > heightIn(-20));
  assert.equal(clock(13.5), "13:30"); assert.equal(clock(23.99), "23:59"); assert.equal(partOfDay(-20, 2), "night"); assert.equal(partOfDay(0, 20), "dusk");
});
