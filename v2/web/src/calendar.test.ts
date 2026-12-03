import test from "node:test";
import assert from "node:assert/strict";
import { RULES, day, easter, nextStart, ruleOn, weekday, ymd } from "./calendar.ts";

const span = (rule: string, y: number) => RULES[rule](y).map((d) => { const t = ymd(d); return `${t.y}-${String(t.m).padStart(2, "0")}-${String(t.d).padStart(2, "0")}`; });

test("the rules give the dates of the research notes", () => {
  assert.deepEqual(ymd(easter(2026)), { y: 2026, m: 4, d: 5 });
  assert.deepEqual(ymd(easter(2027)), { y: 2027, m: 3, d: 28 });
  assert.equal(weekday(day(2026, 11, 30)), 1);                                       // a Monday
  assert.deepEqual(span("winterlights", 2026), ["2026-11-20", "2027-01-03"]);        // confirmed by the city
  assert.deepEqual(span("winterlights", 2027), ["2027-11-19", "2028-01-02"]);
  assert.deepEqual(span("emaischen", 2026), ["2026-04-06", "2026-04-06"]);           // Easter Monday
  assert.deepEqual(span("octave", 2026), ["2026-04-25", "2026-05-10"]);              // a Saturday to a Sunday
  assert.deepEqual(span("musicStages", 2026), ["2026-06-12", "2026-06-14"]);
  assert.deepEqual(span("bluesJazz", 2026), ["2026-07-18", "2026-07-18"]);           // the third Saturday of July
  assert.deepEqual(span("halloween", 2026), ["2026-10-24", "2026-10-31"]);           // the abbey's weekend, to the 31st
});

test("an event over New Year is on in January, and a day outside every rule has none", () => {
  assert.ok(ruleOn("winterlights", day(2026, 11, 30)) && ruleOn("winterlights", day(2027, 1, 2)));
  assert.ok(!ruleOn("winterlights", day(2027, 1, 4)) && !ruleOn("winterlights", day(2026, 11, 19)));
  assert.ok(Object.keys(RULES).every((r) => !ruleOn(r, day(2026, 8, 12))));
  assert.ok(!ruleOn("no such rule", day(2026, 8, 12)));
});

test("the picker goes to an event's next first day, or stays in it", () => {
  assert.deepEqual(ymd(nextStart("octave", day(2026, 11, 30))!), { y: 2027, m: 4, d: 17 });
  assert.deepEqual(ymd(nextStart("winterlights", day(2026, 11, 30))!), { y: 2026, m: 11, d: 30 });
  assert.deepEqual(ymd(nextStart("winterlights", day(2027, 1, 10))!), { y: 2027, m: 11, d: 19 });
});

test("the broadleaved trees are leafless from mid November to the end of March", async () => {
  const { bareOf } = await import("./params.ts");
  const d = (m: number, day: number) => new Date(Date.UTC(2026, m - 1, day, 12));
  for (const [m, day, bare] of [[11, 14, false], [11, 15, true], [12, 1, true], [1, 20, true], [3, 31, true], [4, 1, false], [6, 24, false], [10, 31, false]] as const)
    assert.equal(bareOf(d(m, day)), bare, `${day}.${m}.`);
});

test("snow lies from December to the end of February", async () => {
  const { snowOf, bareOf } = await import("./params.ts");
  const d = (m: number, day: number) => new Date(Date.UTC(2026, m - 1, day, 12));
  for (const [m, day, snow] of [[11, 30, false], [12, 1, true], [1, 15, true], [2, 28, true], [3, 1, false], [7, 1, false]] as const)
    assert.equal(snowOf(d(m, day)), snow, `${day}.${m}.`);
  // snow never lies under trees in leaf: every day of snow is a leafless day
  for (let m = 1; m <= 12; m++) for (const day of [1, 14, 15, 28]) if (snowOf(d(m, day))) assert.ok(bareOf(d(m, day)));
});

test("National Day's eve, the Winterkids' village and the Schueberfouer's last evening", () => {
  const on = (rule: string, y: number, m: number, d: number) => ruleOn(rule, day(y, m, d));
  assert.ok(on("nationalEve", 2026, 6, 22) && !on("nationalEve", 2026, 6, 23) && !on("nationalEve", 2026, 6, 21));
  assert.ok(!on("winterkidsVillage", 2026, 12, 18) && on("winterkidsVillage", 2026, 12, 19) && on("winterkidsVillage", 2027, 1, 3) && !on("winterkidsVillage", 2027, 1, 4));
  // v1's research: 2026 the fair runs from Friday 21 August to Wednesday 9 September, 2025 from 22 August to 10 September
  assert.ok(on("schueberfouerClose", 2026, 9, 9) && !on("schueberfouerClose", 2026, 9, 8) && on("schueberfouerClose", 2025, 9, 10));
});
