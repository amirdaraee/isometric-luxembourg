import { strict as assert } from "node:assert";
import { readFileSync, statSync } from "node:fs";
import { test } from "node:test";
import { beds, birds, pickClip, REST_S, type Clip, type Heard } from "./play.ts";

const S = (o: Partial<Heard> = {}): Heard => ({ pxPerM: 8, hour: 12, el: 40, month: 6, wind: 2, rain: 0, traffic: 0.6, share: { water: 0, trees: 0.3, streets: 0.2, green: 0.3 }, storm: false, snow: false, from: [], ...o });
const L: { clips: Clip[]; credits: { file: string; title: string; by: string; licence: string; page: string }[] } = JSON.parse(readFileSync(new URL("./list.json", import.meta.url), "utf8"));

test("no single sound comes again within a minute", () => {
  const c: Clip[] = [{ kind: "tram", file: "a", s: 10, gain: 1 }, { kind: "tram", file: "b", s: 10, gain: 1 }], last = new Map<string, number>();
  const when: Record<string, number[]> = { a: [], b: [] };
  for (let t = 0; t < 1000; t++) { const k = pickClip(c, "tram", last, t); if (k) { last.set(k.file, t); when[k.file].push(t); } }
  for (const w of Object.values(when)) { assert.ok(w.length > 5); for (let i = 1; i < w.length; i++) assert.ok(w[i] - w[i - 1] >= REST_S + 10); }
});
test("each bird at its time", () => {
  assert.deepEqual(birds(S({ el: -20 })), ["owl"]); assert.ok(birds(S({ el: 3 })).includes("blackbird")); assert.ok(!birds(S({ month: 12, el: 3 })).includes("blackbird")); assert.deepEqual(birds(S({ month: 11 })), ["sparrow"]);
});
test("the beds follow what is seen", () => {
  assert.equal(beds(S()).crowd, 0); assert.ok(beds(S({ from: [{ kind: "crowd", pan: 0, loud: 0.8 }] })).crowd > 0.4); assert.equal(beds(S({ hour: 3, el: -30, from: [{ kind: "crowd", pan: 0, loud: 0.8 }] })).crowd, 0);
  assert.equal(beds(S({ rain: 0.8, snow: true })).rain, 0); assert.ok(beds(S({ rain: 0.8 })).rain > 0.5);
});
test("the recordings: all there, under 5 MB, beds over a minute, each with its maker and an open licence", () => {
  let all = 0;
  for (const c of L.clips) {
    all += statSync(new URL(`./${c.file}.mp3`, import.meta.url)).size;
    if (c.bed) assert.ok(L.clips.filter((x) => x.bed && x.kind === c.kind).reduce((s, x) => s + x.s, 0) >= REST_S, c.file);
    const k = L.credits.find((x) => x.file === c.file); assert.ok(k && k.by && k.page.startsWith("https://"), c.file);
    assert.match(k!.licence, /^(CC0|Public domain|CC BY(-SA)? \d\.\d)/); assert.doesNotMatch(k!.licence, /NC|ND/);
  }
  assert.ok(all < 5e6, `${all}`);
  for (const k of ["tram", "train", "bell", "plane", "rain", "river", "crowd", "traffic", "blackbird", "sparrow"]) assert.ok(L.clips.some((c) => c.kind === k), k);
});
